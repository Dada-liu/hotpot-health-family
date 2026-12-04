"""检索：结构化指标查询 + 混合召回（pg_trgm 字面 + dense 向量，RRF 融合）。"""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.ingest.analyte import AnalyteDict
from app.models.ollama import ModelUnavailable, OllamaClient, get_client_for
from app.settings.reindex import stale_chunk_count
from app.store.models import Chunk, Document, LabResult

if TYPE_CHECKING:
    from app.models.rerank import RerankClient
    from app.settings.service import EffectiveConfig

logger = logging.getLogger(__name__)

# docs/05 第 10 节参数；M3 只有 dense + lexical 两路（sparse 仍缺席）
RRF_K = 60
W_DENSE = 1.0
W_LEXICAL = 0.7
K_DENSE = 40
K_LEXICAL = 20
EF_SEARCH = 80

DOC_TYPE_LABEL = {
    "exam_report": "体检报告",
    "lab_report": "化验单",
    "outpatient_note": "门诊病历",
    "discharge_summary": "出院小结",
    "imaging_report": "影像报告",
    "prescription": "处方",
    "billing": "费用清单",
    "invoice": "发票",
    "vaccine": "疫苗记录",
    "other": "文档",
}

STOPWORDS = {
    "我爸",
    "我妈",
    "我家",
    "这个",
    "那个",
    "这些",
    "那些",
    "什么",
    "怎么",
    "多少",
    "怎么样",
    "是不是",
    "有没有",
    "现在",
    "最近",
    "上次",
    "去年",
    "今年",
    "可以",
    "需要",
    "看看",
}


@dataclass
class ChunkHit:
    chunk: Chunk
    score: float
    matched_terms: list[str]
    source: str = "lexical"  # lexical | dense | fused | reranked


@dataclass
class RetrievalResult:
    hits: list[ChunkHit]  # 融合后的候选（重排前，含 dense 独有）
    lexical: list[ChunkHit]  # 字面路原始命中，供"字面门控"使用
    used_dense: bool = False
    used_rerank: bool = False
    degradations: list[str] = field(default_factory=list)


def doc_label(doc_type: str, doc_date: date | None, org: str | None) -> str:
    label = DOC_TYPE_LABEL.get(doc_type, "文档")
    prefix = doc_date.isoformat() if doc_date else "日期未填"
    return f"{prefix} {label}" + (f" · {org}" if org else "")


def _terms(question: str, dictionary: AnalyteDict) -> list[str]:
    terms: list[str] = []
    for analyte in dictionary.find_question_analytes(question):
        terms.append(analyte.name_cn)
        terms.extend(analyte.aliases[:2])

    latin = re.findall(r"[A-Za-z][A-Za-z0-9\-]{1,15}", question)
    terms.extend(latin)

    for run in re.findall(r"[\u4e00-\u9fa5]{2,}", question):
        if run in STOPWORDS:
            continue
        for size in (3, 2):
            for index in range(0, max(len(run) - size + 1, 0)):
                gram = run[index : index + size]
                if gram not in STOPWORDS:
                    terms.append(gram)

    seen: set[str] = set()
    ordered: list[str] = []
    for term in terms:
        key = term.lower()
        if key in seen:
            continue
        seen.add(key)
        ordered.append(term)
    return ordered[:8]


def lexical_hits(
    db: Session,
    household_id: str,
    member_id: str | None,
    question: str,
    limit: int = 20,
    *,
    member_ids: list[str] | None = None,
) -> list[ChunkHit]:
    terms = _terms(question, AnalyteDict.load(db))
    scope = member_ids or ([member_id] if member_id else [])
    stmt = select(Chunk).join(Document, Document.id == Chunk.document_id).where(
        Chunk.household_id == household_id,
        Chunk.member_id.in_(scope),
        Chunk.is_current.is_(True),
        Document.deleted_at.is_(None),
    )
    if terms:
        stmt = stmt.where(or_(*[Chunk.text.ilike(f"%{term}%") for term in terms]))
    stmt = stmt.order_by(
        func.similarity(Chunk.text, question).desc(),
        Chunk.doc_date.desc().nullslast(),
    ).limit(limit)

    hits: list[ChunkHit] = []
    for chunk in db.scalars(stmt):
        matched = [term for term in terms if term in chunk.text]
        coverage = len(matched) / max(len(terms), 1)
        hits.append(
            ChunkHit(chunk=chunk, score=round(0.4 + 0.6 * coverage, 3), matched_terms=matched)
        )
    return hits


def dense_hits(
    db: Session,
    household_id: str,
    member_id: str | None,
    question: str,
    embedder: OllamaClient,
    limit: int = K_DENSE,
    model_rev: str | None = None,
    *,
    member_ids: list[str] | None = None,
) -> list[ChunkHit]:
    """向量召回。过滤条件全部下推 SQL；dense IS NOT NULL 才有向量可比。

    只取 model_rev 与当前嵌入模型一致的 chunk：换模型后旧向量空间不同，
    混用等于拿错的距离排序（重建完成前由字面召回兜底）。
    """
    vector = embedder.embed([question], dims=1024)[0]
    rev = model_rev or embedder.embed_model_rev
    scope = member_ids or ([member_id] if member_id else [])
    # HNSW 召回参数：ef_search 越大召回越全、扫描越多（docs/05 第 10 节）
    db.execute(text(f"SET LOCAL hnsw.ef_search = {EF_SEARCH}"))
    distance = Chunk.dense.cosine_distance(vector)
    stmt = (
        select(Chunk, distance.label("distance"))
        .join(Document, Document.id == Chunk.document_id)
        .where(
            Chunk.household_id == household_id,
            Chunk.member_id.in_(scope),
            Chunk.is_current.is_(True),
            Document.deleted_at.is_(None),
            Chunk.dense.is_not(None),
            Chunk.model_rev == rev,
        )
        .order_by(distance)
        .limit(limit)
    )
    hits: list[ChunkHit] = []
    # pgvector 的 label 表达式无类型存根（Row 的元素类型插件推断不了），
    # 按 (Chunk, distance) 二元组显式接住
    rows = cast(Sequence[tuple[Any, Any]], db.execute(stmt).all())
    for chunk_raw, dist in rows:
        chunk = cast(Chunk, chunk_raw)
        hits.append(
            ChunkHit(
                chunk=chunk,
                score=round(1.0 - float(dist), 4),
                matched_terms=[],
                source="dense",
            )
        )
    return hits


def rrf_fuse(rankings: list[tuple[list[ChunkHit], float]], k: int = RRF_K) -> list[ChunkHit]:
    """RRF 融合：score = Σ w/(k+rank)。只保留至少两路出现的候选，或单路前 10。"""
    by_id: dict[str, ChunkHit] = {}
    counts: dict[str, int] = {}
    scores: dict[str, float] = {}
    best_rank: dict[str, int] = {}
    best_terms: dict[str, list[str]] = {}
    for hits, weight in rankings:
        for rank, hit in enumerate(hits, start=1):
            cid = hit.chunk.id
            if cid not in by_id:
                by_id[cid] = hit
                best_terms[cid] = hit.matched_terms
                best_rank[cid] = rank
            scores[cid] = scores.get(cid, 0.0) + weight / (k + rank)
            counts[cid] = counts.get(cid, 0) + 1
            best_rank[cid] = min(best_rank[cid], rank)
            if len(hit.matched_terms) > len(best_terms[cid]):
                best_terms[cid] = hit.matched_terms

    fused: list[ChunkHit] = []
    for cid, hit in by_id.items():
        if counts[cid] >= 2 or best_rank[cid] <= 10:
            fused.append(
                ChunkHit(
                    chunk=hit.chunk,
                    score=round(scores[cid], 6),
                    matched_terms=best_terms[cid],
                    source="fused",
                )
            )
    fused.sort(key=lambda h: h.score, reverse=True)
    return fused


def hybrid_hits(
    db: Session,
    household_id: str,
    member_id: str | None,
    question: str,
    *,
    embedder: OllamaClient | None = None,
    config: EffectiveConfig | None = None,
    limit: int | None = None,
    member_ids: list[str] | None = None,
) -> RetrievalResult:
    """字面 + 向量双路召回，RRF 融合取前 limit。向量不可用退回纯字面并标降级。

    "有没有答案"的门控不在本函数：重排只负责排序截断（不做绝对分数门控），
    是否足够由生成节点裁决（docs/05 第 6.2 节）；重排不可用时由调用方按字面命中
    过滤（lexical 字段）。嵌入模型更换后、重建完成前，dense 只命中 model_rev 匹配
    的 chunk；若因此一路为空则标 embedding_stale 降级。
    """
    from app.settings.service import load_config

    cfg = config or load_config(db, household_id)
    retrieval = cfg.values.retrieval
    # 融合上限 = 送重排的候选数（rerank.candidate_k，默认 30，与 M3 的 limit=30 一致）
    final_limit = limit or cfg.values.rerank.candidate_k

    degradations: list[str] = []
    lexical = lexical_hits(
        db, household_id, member_id, question, limit=retrieval.lexical_k, member_ids=member_ids
    )
    rankings: list[tuple[list[ChunkHit], float]] = [(lexical, W_LEXICAL)]
    used_dense = False
    try:
        client = embedder or get_client_for(cfg)
        dense = dense_hits(
            db,
            household_id,
            member_id,
            question,
            client,
            limit=retrieval.dense_k,
            model_rev=cfg.values.embed.model,
            member_ids=member_ids,
        )
        rankings.append((dense, W_DENSE))
        used_dense = True
        if not dense and stale_chunk_count(db, household_id, cfg.values.embed.model) > 0:
            logger.warning("dense index stale household=%s, lexical only", household_id)
            degradations.append("embedding_stale")
    except ModelUnavailable:
        logger.warning("dense recall unavailable, lexical only")
        degradations.append("embedding")

    if not used_dense:
        return RetrievalResult(
            hits=lexical, lexical=lexical, used_dense=False, degradations=degradations
        )
    fused = rrf_fuse(rankings, k=retrieval.rrf_k)[:final_limit]
    return RetrievalResult(
        hits=fused, lexical=lexical, used_dense=True, degradations=degradations
    )


RERANK_IN = 30
RERANK_OUT = 8
# 不做绝对分数门控（原默认 min_rerank_score=0.20，已废）：实测 bge-reranker-v2-m3
# 在单 chunk 语料上无法把"建议部分写了什么"(0.002，应命中) 与 "尿酸是多少"
# (0.024，应拒绝) 分开，任何绝对阈值都双向出错（docs/05 第 4.3/6.2 节 M3 注记）。
# "有没有答案"改由生成节点的 sufficiency 输出裁决（即 docs/05 第 6.2 节的 grade 语义）；
# 重排只负责排序截断，重排离线时的兜底门控是"有字面命中"。


def rerank_pass(
    hits: list[ChunkHit],
    question: str,
    *,
    client: RerankClient | None = None,
    config: EffectiveConfig | None = None,
    top_n: int | None = None,
    candidate_k: int | None = None,
) -> list[ChunkHit] | None:
    """对融合候选按相关度重排，取前 top_n；不按绝对分数丢弃。

    返回 None 表示重排服务不可用，调用方退回融合原序并标降级。
    """
    if not hits:
        return []
    from app.models.rerank import get_reranker, get_reranker_for

    scorer = client or (get_reranker_for(config) if config is not None else get_reranker())
    in_k = candidate_k or RERANK_IN
    out_n = top_n or RERANK_OUT
    scores = scorer.score(question, [hit.chunk.text for hit in hits[:in_k]])
    if scores is None:
        return None
    reranked = [
        ChunkHit(
            chunk=hit.chunk,
            score=round(score, 4),
            matched_terms=hit.matched_terms,
            source="reranked",
        )
        for hit, score in zip(hits[:in_k], scores, strict=True)
    ]
    reranked.sort(key=lambda h: h.score, reverse=True)
    return reranked[:out_n]


def _embedder() -> OllamaClient:
    from app.models.ollama import get_client

    return get_client()


def lab_rows(
    db: Session,
    household_id: str,
    member_id: str | None,
    analyte_ids: list[str],
    limit: int = 20,
    *,
    member_ids: list[str] | None = None,
) -> list[LabResult]:
    if not analyte_ids:
        return []
    scope = member_ids or ([member_id] if member_id else [])
    stmt = (
        select(LabResult)
        .join(Document, Document.id == LabResult.document_id)
        .where(
            LabResult.household_id == household_id,
            LabResult.member_id.in_(scope),
            Document.deleted_at.is_(None),
            LabResult.analyte_id.in_(analyte_ids),
            LabResult.review_status != "rejected",
        )
        # 先按时间倒序截断，保证 limit 内一定包含最新记录；调用方需要时间升序时自行排序。
        # 若按升序 limit，长病史或多指标会把最近一次挤掉，导致"最近一次"和"共 N 次"都错。
        .order_by(LabResult.measured_at.desc().nullslast(), LabResult.created_at.desc())
        .limit(limit)
    )
    return list(db.scalars(stmt))
