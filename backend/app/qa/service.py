"""问答编排：守卫 → 路由（结构化 / 叙述）→ 证据 → 答案 → 引用校验。"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingest.analyte import AnalyteDict
from app.qa import guard
from app.qa.generate import generate_narrative
from app.retrieve.search import ChunkHit, doc_label, hybrid_hits, lab_rows, rerank_pass
from app.settings.service import load_config
from app.store.models import Document, LabResult, Member

logger = logging.getLogger(__name__)

FLAG_TEXT = {
    "high": "高于参考范围",
    "low": "低于参考范围",
    "normal": "在参考范围内",
    "unknown": "没标注参考范围",
}
DISCLAIMER = "以上是档案原文与数值的整理，不构成医疗建议。"
MAX_STRUCTURED_GROUPS = 10  # 单次结构化回答最多展开的指标数；超过则提示"另有 N 项"
MAX_SERIES_POINTS = 24  # 单条序列最多返回的点数


@dataclass
class Citation:
    handle: str
    kind: str
    document_id: str
    page_no: int
    bbox: list[float] | None
    title: str
    snippet: str
    unconfirmed: bool = False
    member_name: str | None = None


@dataclass
class Answer:
    intent: str
    answer: str
    citations: list[Citation] = field(default_factory=list)
    risk: str | None = None
    note: str | None = None
    degraded: bool = False
    latency_ms: int = 0
    member_scope: str = "self"
    series: list[dict] = field(default_factory=list)
    trace: dict = field(default_factory=dict)


def _fmt(value: float | None) -> str:
    if value is None:
        return "—"
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:g}"


def _range_text(row: LabResult) -> str:
    if row.ref_low is None or row.ref_high is None:
        return ""
    return f"参考 {_fmt(row.ref_low)}–{_fmt(row.ref_high)} {row.unit or ''}".strip()


def _doc_title(db: Session, document_id: str, cache: dict[str, str]) -> str:
    if document_id in cache:
        return cache[document_id]
    doc = db.get(Document, document_id)
    title = doc_label(doc.doc_type, doc.doc_date, doc.org) if doc else "档案文档"
    cache[document_id] = title
    return title


def _add_lab_citation(
    db: Session,
    row: LabResult,
    handle: str,
    cache: dict[str, str],
    member_names: dict[str, str],
) -> Citation:
    return Citation(
        handle=handle,
        kind="lab",
        document_id=row.document_id,
        page_no=row.page_no,
        bbox=list(row.bbox) if row.bbox else None,
        title=_doc_title(db, row.document_id, cache),
        snippet=row.source_text,
        member_name=member_names.get(row.member_id),
    )


def _add_chunk_citation(hit: ChunkHit, handle: str, member_names: dict[str, str]) -> Citation:
    chunk = hit.chunk
    return Citation(
        handle=handle,
        kind="chunk",
        document_id=chunk.document_id,
        page_no=chunk.page_no,
        bbox=list(chunk.bbox) if chunk.bbox else None,
        title=doc_label(chunk.doc_type, chunk.doc_date, chunk.org),
        snippet=chunk.text[:160],
        member_name=member_names.get(chunk.member_id),
    )


def _mark_unconfirmed(db: Session, citations: list[Citation]) -> bool:
    """给引用标注来源文档是否尚未确认；返回是否存在未确认来源。"""
    document_ids = {item.document_id for item in citations}
    if not document_ids:
        return False
    pending = set(
        db.scalars(
            select(Document.id).where(
                Document.id.in_(document_ids),
                Document.review_status.in_(["pending", "partial"]),
            )
        )
    )
    for item in citations:
        item.unconfirmed = item.document_id in pending
    return bool(pending)


def _series_for_group(
    name: str, items: list[LabResult], member_names: dict[str, str]
) -> list[dict]:
    """按单位拆分序列：跨单位不合并，也不做差值（docs/05 第 3 节）。"""
    buckets: dict[str | None, list[LabResult]] = {}
    for row in items:
        if row.value_num is None or row.measured_at is None:
            continue
        buckets.setdefault(row.unit, []).append(row)
    out: list[dict] = []
    for unit, rows in buckets.items():
        rows.sort(key=lambda row: (row.measured_at is None, row.measured_at, row.created_at))
        latest = rows[-1]
        out.append(
            {
                "analyte_id": latest.analyte_id or name,
                "analyte_name": name,
                "unit": unit,
                "ref_low": latest.ref_low,
                "ref_high": latest.ref_high,
                "member_id": latest.member_id,
                "member_name": member_names.get(latest.member_id),
                "points": [
                    {
                        "measured_at": row.measured_at,
                        "value_num": row.value_num,
                        "value_text": row.value_text,
                        "flag": row.flag,
                        "document_id": row.document_id,
                        "page_no": row.page_no,
                    }
                    for row in rows[-MAX_SERIES_POINTS:]
                ],
            }
        )
    return out


def _structured_answer(
    db: Session,
    rows: list[LabResult],
    member_names: dict[str, str],
    *,
    scope: str = "self",
) -> Answer:
    cache: dict[str, str] = {}
    citations: list[Citation] = []
    groups: dict[tuple[str, str], list[LabResult]] = {}
    for row in rows:
        groups.setdefault((row.member_id, row.analyte_name), []).append(row)

    multi_member = scope == "all" and len(member_names) > 1
    sentences: list[str] = []
    series: list[dict] = []
    shown = list(groups.items())[:MAX_STRUCTURED_GROUPS]
    for (member_id, name), items in shown:
        items.sort(key=lambda r: (r.measured_at is None, r.measured_at, r.created_at))
        earliest, latest = items[0], items[-1]
        series.extend(_series_for_group(name, items, member_names))

        ref = _range_text(latest)
        handle = f"S{len(citations) + 1}"
        citations.append(_add_lab_citation(db, latest, handle, cache, member_names))
        latest_date = latest.measured_at.isoformat() if latest.measured_at else "日期未填"
        label = f"{member_names.get(member_id, '成员')}的「{name}」" if multi_member else f"「{name}」"
        sentence = (
            f"{label}共 {len(items)} 次记录，最近一次 {latest_date} 为 "
            f"{latest.value_text} {latest.unit or ''}（{ref}），{FLAG_TEXT.get(latest.flag, '')}"
            f"[{handle}]"
        ).replace("（）", "")
        if len(items) > 1:
            early_date = earliest.measured_at.isoformat() if earliest.measured_at else "日期未填"
            handle2 = f"S{len(citations) + 1}"
            citations.append(_add_lab_citation(db, earliest, handle2, cache, member_names))
            delta = None
            # 单位不同不做减法：docs/05 第 3 节要求单位不一致时分组展示，不合并。
            if (
                latest.value_num is not None
                and earliest.value_num is not None
                and latest.unit == earliest.unit
            ):
                delta = latest.value_num - earliest.value_num
            delta_text = f"，变化 {delta:+.1f}".rstrip("0").rstrip(".") if delta is not None else ""
            sentence += (
                f"；最早一次 {early_date} 为 {earliest.value_text} {earliest.unit or ''}"
                f"[{handle2}]{delta_text}"
            )
        sentences.append(sentence)

    answer = "档案里的记录：" + "；".join(sentences) + "。"
    unconfirmed = _mark_unconfirmed(db, citations)
    notes: list[str] = []
    hidden = max(len(groups) - len(shown), 0)
    if hidden:
        notes.append(f"另有 {hidden} 项指标未展开，可指定指标名再问。")
    if unconfirmed:
        notes.append(UNCONFIRMED_NOTE)
    return Answer(
        intent="structured",
        answer=answer + DISCLAIMER,
        citations=citations,
        note="；".join(notes) if notes else None,
        degraded=False,  # 结构化路径按设计就是确定性 SQL 输出，非降级
        member_scope=scope,
        series=series,
    )


def _sentences(text: str, terms: list[str]) -> list[str]:
    parts = re.split(r"[。；;\n]", text)
    picked = [part.strip() for part in parts if part.strip() and any(t in part for t in terms)]
    if picked:
        return picked[:2]
    head = parts[0].strip() if parts else text.strip()
    return [head[:120]] if head else []


def _template_narrative(
    db: Session, hits: list[ChunkHit], member_names: dict[str, str], scope: str = "self"
) -> Answer:
    """降级兜底：每个命中块抽一句原文，最多 3 篇（M1 行为）。"""
    del db
    citations: list[Citation] = []
    pieces: list[str] = []
    for hit in hits[:3]:
        handle = f"S{len(citations) + 1}"
        citation = _add_chunk_citation(hit, handle, member_names)
        citations.append(citation)
        who = f"{citation.member_name}·" if scope == "all" and citation.member_name else ""
        for sentence in _sentences(hit.chunk.text, hit.matched_terms)[:1]:
            pieces.append(
                f"{who}《{citation.title}》第 {hit.chunk.page_no} 页：「{sentence}」[{handle}]"
            )

    answer = "在档案里找到这些原文：" + "；".join(pieces) + "。" + DISCLAIMER
    return Answer(
        intent="narrative",
        answer=answer,
        citations=citations,
        degraded=True,
        member_scope=scope,
    )


_DEGRADATION_NOTES = {
    "embedding": "向量模型暂不可用，本次仅按字面命中检索。",
    "embedding_stale": "嵌入模型已更换，索引重建完成前本次仅按字面命中检索。",
    "rerank": "重排服务暂不可用，本次按融合分数排序。",
    "llm": "生成模型暂不可用或引用校验未通过，以下为原文摘录。",
}
UNCONFIRMED_NOTE = "其中部分内容来自尚未确认的自动识别，请对照原报告核对。"


def _note(degradations: list[str], unconfirmed: bool = False) -> str | None:
    notes = [
        _DEGRADATION_NOTES[code]
        for code in ("embedding", "embedding_stale", "rerank", "llm")
        if code in degradations
    ]
    if unconfirmed:
        notes.append(UNCONFIRMED_NOTE)
    return "；".join(notes) if notes else None


def _refusal(result: guard.GuardResult, question: str) -> Answer:
    del question
    risk_intent = {
        "emergency": "refuse_emergency",
        "diagnosis": "refuse_diagnosis",
        "medication": "refuse_medication",
        "legal": "refuse_legal",
        "third_party": "refuse_third_party",
    }[result.risk]
    return Answer(intent=risk_intent, answer=result.answer, risk=result.risk, note=result.advice)


def _trace(hits: list[ChunkHit], degradations: list[str], used_rerank: bool) -> dict:
    return {
        "candidates": [
            {
                "document_id": hit.chunk.document_id,
                "chunk_id": hit.chunk.id,
                "member_id": hit.chunk.member_id,
                "score": hit.score,
                "source": hit.source,
            }
            for hit in hits[:20]
        ],
        "degradations": sorted(set(degradations)),
        "used_rerank": used_rerank,
    }


def ask(
    db: Session,
    member: Member,
    question: str,
    *,
    members: list[Member] | None = None,
    member_scope: str = "self",
) -> Answer:
    """members 为空时只查 member；传入多个成员即为全家范围。"""
    started = time.perf_counter()
    question = question.strip()
    scope_members = members or [member]
    member_ids = [item.id for item in scope_members]
    member_names = {item.id: item.name for item in scope_members}
    scope = "all" if member_scope == "all" else "self"

    blocked = guard.check(question)
    if blocked is not None:
        answer = _refusal(blocked, question)
        answer.member_scope = scope
        answer.latency_ms = int((time.perf_counter() - started) * 1000)
        return answer

    dictionary = AnalyteDict.load(db)
    analytes = dictionary.find_question_analytes(question)
    if analytes:
        rows = lab_rows(
            db,
            member.household_id,
            None,
            [item.id for item in analytes],
            member_ids=member_ids,
        )
        if rows:
            answer = _structured_answer(db, rows, member_names, scope=scope)
            answer.latency_ms = int((time.perf_counter() - started) * 1000)
            return answer
        # 问到具体指标却没有结构化记录：按 docs/05 第 3 节直接说"没找到"，
        # 不退回向量检索，避免用相关叙述冒充数字。
        names = "、".join(item.name_cn for item in analytes)
        answer = Answer(
            intent="no_answer",
            answer=f"档案里没有找到「{names}」的指标记录。可以先补充上传对应的化验单，再问一次。",
            degraded=False,
            member_scope=scope,
        )
        answer.latency_ms = int((time.perf_counter() - started) * 1000)
        return answer

    cfg = load_config(db, member.household_id)
    result = hybrid_hits(
        db,
        member.household_id,
        None,
        question,
        config=cfg,
        member_ids=member_ids,
    )
    candidates = result.hits
    if cfg.values.rerank.enabled:
        reranked = rerank_pass(
            candidates,
            question,
            config=cfg,
            top_n=cfg.values.rerank.top_n,
            candidate_k=cfg.values.rerank.candidate_k,
        )
        if reranked is not None:
            candidates = reranked
            result.used_rerank = True
        else:
            result.degradations.append("rerank")
    if result.used_rerank:
        hits = candidates  # 重排只排序截断，不做绝对分数门控
    else:
        lexical_ids = {hit.chunk.id for hit in result.lexical}
        hits = [hit for hit in candidates if hit.chunk.id in lexical_ids]
    hits = hits[: cfg.values.retrieval.final_k]

    # 检索后二次校验成员范围：即使 SQL 过滤写错或未来加了缓存，串号也不会进答案。
    allowed = set(member_ids)
    checked = [hit for hit in hits if hit.chunk.member_id in allowed]
    if len(checked) != len(hits):
        logger.warning("dropped %d chunks outside member scope", len(hits) - len(checked))
    hits = checked

    if not hits:
        answer = Answer(
            intent="no_answer",
            answer="档案里没有找到相关资料。可以先导入对应的体检报告或化验单，再问一次。",
            note=_note(result.degradations),
            degraded=bool(result.degradations),
            member_scope=scope,
            trace=_trace([], result.degradations, result.used_rerank),
        )
        answer.latency_ms = int((time.perf_counter() - started) * 1000)
        return answer

    degradations = list(result.degradations)
    generated = generate_narrative(db, question, hits, config=cfg)
    if generated is not None and not generated.sufficient:
        # 生成节点裁决证据不足（grade 语义）：确定性"没找到"话术，不用模型措辞
        answer = Answer(
            intent="no_answer",
            answer="档案里没有找到相关资料。可以先导入对应的体检报告或化验单，再问一次。",
            note=_note(degradations),
            degraded=bool(degradations),
            member_scope=scope,
        )
    elif generated is not None:
        cache: dict[str, str] = {}
        citations = [
            Citation(
                handle=item.handle,
                kind="chunk",
                document_id=item.document_id,
                page_no=item.page_no,
                bbox=item.bbox,
                title=_doc_title(db, item.document_id, cache),
                snippet=item.snippet,
                member_name=None,
            )
            for item in generated.citations
        ]
        _fill_member_names(db, citations, member_names)
        unconfirmed = _mark_unconfirmed(db, citations)
        answer = Answer(
            intent="narrative",
            answer=generated.answer_md + DISCLAIMER,
            citations=citations,
            note=_note(degradations, unconfirmed),
            degraded=bool(degradations),
            member_scope=scope,
        )
    else:
        degradations.append("llm")
        answer = _template_narrative(db, hits, member_names, scope)
        unconfirmed = _mark_unconfirmed(db, answer.citations)
        answer.note = _note(degradations, unconfirmed)
    answer.trace = _trace(hits, degradations, result.used_rerank)
    answer.latency_ms = int((time.perf_counter() - started) * 1000)
    return answer


def _fill_member_names(
    db: Session, citations: list[Citation], member_names: dict[str, str]
) -> None:
    """生成式引用只带 document_id，补上成员名以便全家范围标注归属。"""
    ids = {item.document_id for item in citations}
    if not ids:
        return
    rows = db.execute(
        select(Document.id, Document.member_id).where(Document.id.in_(ids))
    ).all()
    table = {doc_id: member_names.get(member_id) for doc_id, member_id in rows}
    for item in citations:
        item.member_name = table.get(item.document_id)
