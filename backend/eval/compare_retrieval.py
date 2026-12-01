"""M3 检索对比运行器：纯字面 vs 向量（RRF 融合） vs 向量+重排。

对 eval/m3_paraphrase.json 的每个改写问法，记录 gold chunk 在各配置下的
命中与否与名次，输出 markdown 表格到 eval/reports/。

用法（需要真实 PG、Ollama；重排列需要 models/rerank 服务在线）：
    cd backend && FHK_SECRET_KEY=$(openssl rand -hex 32) \
      ../.venv/bin/python eval/compare_retrieval.py
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.core.db import get_session_factory  # noqa: E402
from app.core.ids import new_id  # noqa: E402
from app.ingest.pipeline import ingest_document  # noqa: E402
from app.models.rerank import get_reranker  # noqa: E402
from app.retrieve.search import (  # noqa: E402
    RERANK_IN,
    hybrid_hits,
    lexical_hits,
    rerank_pass,
)
from app.store.models import Document, Household, Member  # noqa: E402
from tests.conftest import make_lab_pdf  # noqa: E402

EVAL_DIR = Path(__file__).resolve().parent
REPORTS_DIR = EVAL_DIR.parents[1] / "eval" / "reports"


@dataclass
class ModeResult:
    hit: bool
    rank: int | None


def _rank_of_keyword(hits, keyword: str) -> int | None:
    for index, hit in enumerate(hits, start=1):
        if keyword in hit.chunk.text:
            return index
    return None


def _seed_document(db) -> tuple[str, str]:
    household = Household(id=new_id("hh"), name="对比评测家庭")
    member = Member(
        id=new_id("mem"),
        household_id=household.id,
        name="王建国",
        relation="父亲",
        sex="male",
    )
    db.add_all([household, member])
    db.flush()
    document = Document(
        id=new_id("doc"),
        household_id=household.id,
        member_id=member.id,
        doc_type="other",
        status="uploaded",
        sha256="eval-" + new_id("sha"),
        mime="application/pdf",
        file_path="eval-fixture",
        file_size=0,
    )
    db.add(document)
    db.flush()
    ingest_document(db, document, make_lab_pdf())
    return household.id, member.id


def main() -> None:
    cases = json.loads((EVAL_DIR / "m3_paraphrase.json").read_text(encoding="utf-8"))["cases"]
    session = get_session_factory()()
    try:
        household_id, member_id = _seed_document(session)
        rows: list[list[str]] = []
        hit_counts = {"字面": 0, "向量": 0, "向量+重排": 0}
        mrr_totals = {"字面": 0.0, "向量": 0.0, "向量+重排": 0.0}
        rerank_online = get_reranker().healthy()
        for case in cases:
            question = case["question"]
            keyword = case["gold_keyword"]
            lexical = lexical_hits(session, household_id, member_id, question)
            fused = hybrid_hits(session, household_id, member_id, question).hits
            reranked = rerank_pass(fused, question) if rerank_online else None
            modes = {
                "字面": lexical,
                "向量": fused,
                "向量+重排": reranked if reranked is not None else [],
            }
            line = [case["id"], question]
            for name, hits in modes.items():
                rank = _rank_of_keyword(hits, keyword)
                hit = rank is not None
                hit_counts[name] += int(hit)
                mrr_totals[name] += 1.0 / rank if rank else 0.0
                line.append(f"{'命中' if hit else '未命中'}@{rank or '-'}")
            rows.append(line)

        total = len(cases)
        summary = [
            "| 配置 | 命中 | Hit@8 | MRR |",
            "| --- | --- | --- | --- |",
        ]
        for name in ("字面", "向量", "向量+重排"):
            summary.append(
                f"| {name} | {hit_counts[name]}/{total} "
                f"| {hit_counts[name] / total:.2f} | {mrr_totals[name] / total:.3f} |"
            )
        table = [
            "| 用例 | 问法 | 纯字面 | 向量（RRF） | 向量+重排 |",
            "| --- | --- | --- | --- | --- |",
            *[f"| {' | '.join(row)} |" for row in rows],
        ]
        note = "" if rerank_online else "\n> 重排服务不在线，向量+重排列为空；`make rerank` 起服务后重跑。\n"
        report = "\n".join(
            [
                f"# M3 改写问法检索对比（{datetime.now(UTC).isoformat()}）",
                "",
                f"- 语料：单份合成检验报告（make_lab_pdf），{total} 个改写问法。",
                "- 口径：gold chunk = 含 gold_keyword 的 chunk；名次为 top 列表中的位置（1 起）。",
                f"- RERANK_IN={RERANK_IN}。",
                note,
                *summary,
                "",
                *table,
                "",
            ]
        )
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        out = REPORTS_DIR / f"m3_paraphrase_{stamp}.md"
        out.write_text(report, encoding="utf-8")
        print(report)
        print(f"报告已写入 {out}")
    finally:
        session.close()


if __name__ == "__main__":
    main()
