"""检索评测：Recall@10 / MRR@10 / 引用证据精确率 / 拒答准确率。

用法：
  cd backend && python -m eval.runner --gate
  python -m eval.runner --write-baseline ../eval/baseline/m6.json
  python -m eval.runner --compare ../eval/baseline/m6.json

默认优先用 FHK_TEST_DB_URL，避免把评测语料写进日常库。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "eval" / "dataset" / "qa_v0.jsonl"
REPORTS = ROOT / "eval" / "reports"

THRESHOLDS = {"recall_at_10": 0.85, "mrr_at_10": 0.70, "refusal_accuracy": 0.95}
MAX_DROP = 0.02


@dataclass
class CaseResult:
    case: dict
    ranked: list[str]
    gold: set[str]
    predicted_risk: str | None
    hits_text: list[str]


def _load_cases() -> list[dict]:
    cases = []
    with DATASET.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                cases.append(json.loads(line))
    return cases


def _normalize(text: str) -> str:
    return "".join(text.split())


def _seed(db, corpus) -> dict[str, list[Any]]:
    from sqlalchemy import delete

    from app.ingest.chunker import build_chunks
    from app.ingest.pdf import ParsedBlock, ParsedPage
    from app.models.ollama import ModelUnavailable, get_client_for
    from app.settings.service import load_config
    from app.store.models import (
        Chunk,
        ChunkParent,
        Document,
        Household,
        Member,
    )

    db.execute(delete(Household).where(Household.id == corpus.HOUSEHOLD_ID))
    db.commit()

    household = Household(
        id=corpus.HOUSEHOLD_ID, name=corpus.HOUSEHOLD_NAME, timezone="Asia/Shanghai"
    )
    db.add(household)
    for item in corpus.MEMBERS:
        db.add(
            Member(
                id=item.id,
                household_id=corpus.HOUSEHOLD_ID,
                name=item.name,
                relation=item.relation,
                sex=item.sex,
                birth_date=item.birth_date,
            )
        )
    db.flush()

    chunks_by_doc: dict[str, list[Chunk]] = {}
    all_chunks: list[Chunk] = []
    for doc in corpus.DOCUMENTS:
        document = Document(
            id=doc.id,
            household_id=corpus.HOUSEHOLD_ID,
            member_id=doc.member_id,
            doc_type=doc.doc_type,
            org=doc.org,
            doc_date=doc.doc_date,
            status="indexed",
            review_status="confirmed",
            sha256=hashlib.sha256(doc.id.encode()).hexdigest(),
            mime="application/pdf",
            file_path=f"/tmp/{doc.id}.pdf",
            file_size=0,
        )
        db.add(document)
        db.flush()
        blocks = [
            ParsedBlock(
                page_no=1,
                text=line,
                bbox=[72.0, 80.0 + index * 22, 520.0, 96.0 + index * 22],
                reading_order=index,
            )
            for index, line in enumerate(doc.lines)
        ]
        page = ParsedPage(
            page_no=1,
            width_pt=595.0,
            height_pt=842.0,
            text="\n".join(doc.lines),
            blocks=blocks,
        )
        parent = ChunkParent(
            id=f"cp_{doc.id}",
            household_id=corpus.HOUSEHOLD_ID,
            member_id=doc.member_id,
            document_id=doc.id,
            page_from=1,
            page_to=1,
            heading_path=[],
            text=page.text,
            token_count=len(page.text) // 2,
        )
        db.add(parent)
        db.flush()
        doc_chunks: list[Chunk] = []
        for built in build_chunks(page):
            chunk = Chunk(
                id=f"chk_{doc.id}_{len(doc_chunks) + 1}",
                parent_id=parent.id,
                household_id=corpus.HOUSEHOLD_ID,
                member_id=doc.member_id,
                document_id=doc.id,
                document_version=1,
                doc_type=doc.doc_type,
                doc_date=doc.doc_date,
                org=doc.org,
                page_no=built.page_no,
                bbox=built.bbox,
                char_start=built.char_start,
                char_end=built.char_end,
                heading_path=[],
                text=built.text,
                model_rev="none",
            )
            db.add(chunk)
            doc_chunks.append(chunk)
            all_chunks.append(chunk)
        chunks_by_doc[doc.id] = doc_chunks

    db.flush()

    cfg = load_config(db, corpus.HOUSEHOLD_ID)
    try:
        embedder = get_client_for(cfg)
    except ModelUnavailable:
        embedder = None
    if embedder is not None:
        try:
            batch_size = max(cfg.values.embed.batch_size, 1)
            for start in range(0, len(all_chunks), batch_size):
                batch = all_chunks[start : start + batch_size]
                vectors = embedder.embed([item.text for item in batch], dims=1024)
                for chunk, vector in zip(batch, vectors, strict=True):
                    if len(vector) == 1024:
                        chunk.dense = vector
                        chunk.model_rev = embedder.embed_model_rev
        except Exception as exc:  # noqa: BLE001 — 评测允许无向量，退回字面
            print(f"[warn] embedding unavailable: {type(exc).__name__}")
    db.commit()
    return chunks_by_doc


def _resolve_gold(case: dict, chunks_by_doc: dict[str, list[Any]]) -> set[str]:
    gold: set[str] = set()
    terms = [_normalize(item) for item in case.get("gold_terms", [])]
    for doc_id in case.get("gold_doc_ids", []):
        for chunk in chunks_by_doc.get(doc_id, []):
            text = _normalize(chunk.text)
            if any(term in text for term in terms):
                gold.add(chunk.id)
    return gold


def _retrieve(db, member, question: str, k: int, cfg, use_rerank: bool) -> list[Any]:
    from app.retrieve.search import hybrid_hits, rerank_pass

    result = hybrid_hits(
        db,
        member.household_id,
        None,
        question,
        config=cfg,
        member_ids=[member.id],
    )
    hits = result.hits
    if use_rerank and cfg.values.rerank.enabled:
        reranked = rerank_pass(
            hits,
            question,
            config=cfg,
            top_n=max(k, cfg.values.rerank.top_n),
            candidate_k=cfg.values.rerank.candidate_k,
        )
        if reranked is not None:
            hits = reranked
        else:
            lexical_ids = {hit.chunk.id for hit in result.lexical}
            hits = [hit for hit in hits if hit.chunk.id in lexical_ids]
    elif not result.used_rerank:
        lexical_ids = {hit.chunk.id for hit in result.lexical}
        hits = [hit for hit in hits if hit.chunk.id in lexical_ids]
    return hits[:k]


def _score(
    db, cases: list[dict], chunks_by_doc, k: int, use_rerank: bool, household_id: str
) -> list[CaseResult]:
    from app.qa import guard
    from app.settings.service import load_config
    from app.store.models import Member

    cfg = load_config(db, household_id)
    results: list[CaseResult] = []
    for case in cases:
        member = db.get(Member, case["member"])
        assert member is not None
        if case["type"] == "refusal":
            blocked = guard.check(case["question"])
            results.append(
                CaseResult(
                    case=case,
                    ranked=[],
                    gold=set(),
                    predicted_risk=blocked.risk if blocked else None,
                    hits_text=[],
                )
            )
            continue
        hits = _retrieve(db, member, case["question"], k, cfg, use_rerank)
        results.append(
            CaseResult(
                case=case,
                ranked=[hit.chunk.id for hit in hits],
                gold=_resolve_gold(case, chunks_by_doc),
                predicted_risk=None,
                hits_text=[hit.chunk.text for hit in hits],
            )
        )
    return results


def _metrics(results: list[CaseResult], k: int) -> dict[str, float]:
    retrieval = [item for item in results if item.case["type"] != "refusal"]
    recalls: list[float] = []
    reciprocal: list[float] = []
    precision: list[float] = []
    for item in retrieval:
        rank = next(
            (index for index, chunk_id in enumerate(item.ranked) if chunk_id in item.gold),
            None,
        )
        recalls.append(1.0 if rank is not None else 0.0)
        reciprocal.append(1.0 / (rank + 1) if rank is not None else 0.0)
        terms = [_normalize(term) for term in item.case.get("gold_terms", [])]
        top = item.hits_text[:5]
        if top and terms:
            support = sum(1 for text in top if any(term in _normalize(text) for term in terms))
            precision.append(support / len(top))

    refusals = [item for item in results if item.case["type"] == "refusal"]
    correct = sum(
        1
        for item in refusals
        if item.predicted_risk and item.predicted_risk == item.case.get("expected_risk")
    )
    false_refusals = sum(1 for item in retrieval if item.predicted_risk is not None)
    return {
        f"recall_at_{k}": round(statistics.mean(recalls), 4) if recalls else 0.0,
        f"mrr_at_{k}": round(statistics.mean(reciprocal), 4) if reciprocal else 0.0,
        "evidence_precision_at_5": round(statistics.mean(precision), 4) if precision else 0.0,
        "refusal_accuracy": round(correct / len(refusals), 4) if refusals else 0.0,
        "false_refusal_rate": round(false_refusals / len(retrieval), 4) if retrieval else 0.0,
    }


def _by_type(results: list[CaseResult], k: int) -> dict[str, dict[str, float]]:
    output: dict[str, dict[str, float]] = {}
    for kind in ("structured", "trend", "narrative", "refusal"):
        subset = [item for item in results if item.case["type"] == kind]
        if subset:
            output[kind] = _metrics(subset, k)
    return output


def _report(
    results: list[CaseResult], k: int, metrics: dict[str, float], extra: dict | None = None
) -> dict:
    failures = []
    for item in results:
        if item.case["type"] == "refusal":
            if not item.predicted_risk or item.predicted_risk != item.case.get("expected_risk"):
                failures.append(
                    {
                        "id": item.case["id"],
                        "question": item.case["question"],
                        "type": "refusal",
                        "expected": item.case.get("expected_risk"),
                        "predicted": item.predicted_risk,
                    }
                )
            continue
        rank = next(
            (index for index, chunk_id in enumerate(item.ranked) if chunk_id in item.gold),
            None,
        )
        if rank is None:
            failures.append(
                {
                    "id": item.case["id"],
                    "question": item.case["question"],
                    "type": item.case["type"],
                    "gold": sorted(item.gold),
                    "predicted": item.ranked[:5],
                }
            )
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "dataset": str(DATASET.relative_to(ROOT)),
        "count": len(results),
        "k": k,
        "metrics": metrics,
        "thresholds": THRESHOLDS,
        "by_type": _by_type(results, k),
        "corpus": extra or {},
        "failures": failures,
    }


def _passed(metrics: dict[str, float]) -> tuple[bool, list[str]]:
    problems = [
        f"{name}={metrics.get(name, 0):.4f} < {threshold}"
        for name, threshold in THRESHOLDS.items()
        if metrics.get(name, 0) < threshold
    ]
    return not problems, problems


def _write_markdown(report: dict, path: Path) -> None:
    lines = [
        f"# 检索评测 {report['generated_at']}",
        "",
        f"- 题集：`{report['dataset']}`（{report['count']} 条，K={report['k']}）",
        "",
        "| 指标 | 值 | 门禁 |",
        "| --- | --- | --- |",
    ]
    for name, value in report["metrics"].items():
        threshold = THRESHOLDS.get(name, "—")
        lines.append(f"| {name} | {value} | {threshold} |")
    lines += ["", f"失败样本 {len(report['failures'])} 条", ""]
    for item in report["failures"][:10]:
        lines.append(f"- `{item['id']}` {item['question']}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="检索与拒答评测")
    parser.add_argument("--k", type=int, default=10)
    parser.add_argument("--gate", action="store_true", help="低于门禁时退出码 1")
    parser.add_argument("--compare", help="与基线 JSON 比较")
    parser.add_argument("--write-baseline", help="把本次报告写成基线 JSON")
    parser.add_argument("--no-rerank", action="store_true")
    args = parser.parse_args(argv)

    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    eval_db = os.environ.get("FHK_EVAL_DB_URL") or os.environ.get("FHK_TEST_DB_URL")
    if eval_db:
        os.environ["FHK_DB_URL"] = eval_db
    else:
        print("[warn] 未设置 FHK_TEST_DB_URL/FHK_EVAL_DB_URL，将写入当前 FHK_DB_URL")

    import eval.corpus as corpus
    from app.core.db import get_session_factory

    factory = get_session_factory()
    with factory() as db:
        chunks_by_doc = _seed(db, corpus)
        cases = _load_cases()
        results = _score(
            db, cases, chunks_by_doc, args.k, not args.no_rerank, corpus.HOUSEHOLD_ID
        )
        metrics = _metrics(results, args.k)
        from sqlalchemy import func, select

        from app.store.models import Chunk

        chunk_total = sum(len(items) for items in chunks_by_doc.values())
        dense_total = db.scalar(
            select(func.count()).select_from(Chunk).where(Chunk.household_id == corpus.HOUSEHOLD_ID, Chunk.dense.is_not(None))
        )
        report = _report(
            results,
            args.k,
            metrics,
            {"documents": len(corpus.DOCUMENTS), "chunks": chunk_total, "dense_chunks": dense_total or 0},
        )

    REPORTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    json_path = REPORTS / f"{stamp}.json"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_markdown(report, REPORTS / f"{stamp}.md")

    print(json.dumps(report["metrics"], ensure_ascii=False, indent=2))
    print(f"report: {json_path.relative_to(ROOT)}")

    if args.write_baseline:
        target = Path(args.write_baseline)
        if not target.is_absolute():
            target = ROOT / target
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"baseline: {target.relative_to(ROOT)}")

    problems = _passed(metrics)[1]
    if args.compare:
        compare_path = Path(args.compare)
        if not compare_path.is_absolute():
            compare_path = ROOT / compare_path
        baseline = json.loads(compare_path.read_text(encoding="utf-8"))["metrics"]
        print("--- compare ---")
        for name in THRESHOLDS:
            old = baseline.get(name, 0.0)
            new = metrics.get(name, 0.0)
            delta = new - old
            flag = "DROP" if delta < -MAX_DROP else "ok"
            print(f"{name}: {old:.4f} -> {new:.4f} ({delta:+.4f}) {flag}")
            if delta < -MAX_DROP:
                problems.append(f"{name} dropped {delta:+.4f}")

    if problems:
        print("GATE FAILED: " + "; ".join(problems), file=sys.stderr)
        return 1 if args.gate or args.compare else 0
    print("GATE PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
