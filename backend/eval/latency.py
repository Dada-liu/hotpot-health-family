"""首字延迟与端到端延迟的 P50/P95 测量与门禁。

用法：
  cd backend && python -m eval.latency --gate --runs 20
  python -m eval.latency --real --runs 5

默认把 OllamaClient.chat_stream / embed 换成假实现，只度量流水线自身开销
（检索 + 提示词组装 + JSON 增量解码 + SSE 下发），CI 上可复现；--real 走真模型，
数字只作参考：单机 CPU 推理波动大，不能当门禁。

阈值来自 docs/08 第 5.4 节：FHK_TTFT_P95_MS（默认 2500）、FHK_TOTAL_P95_MS（默认 8000）。
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "eval" / "reports"
REPORT_PATH = REPORTS / "latency.json"

TTFT_LIMIT_MS = float(os.environ.get("FHK_TTFT_P95_MS", "2500"))
TOTAL_LIMIT_MS = float(os.environ.get("FHK_TOTAL_P95_MS", "8000"))

DECODE_TOKENS = 40
DECODE_DELAY_S = 0.01

CANDIDATES = ["饮食上有什么建议", "这份化验单怎么说", "最近一次检查有什么问题"]


def _percentile(values: list[float], ratio: float) -> float:
    """最近秩法分位数：小样本下比插值更保守，不会把一条慢请求抹平。"""
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(ratio * len(ordered)) - 1))
    return round(ordered[index], 1)


def _fake_chat_stream(self: Any, messages: list[Any], timeout: float | None = None):
    """假模型：把证据里的原文片段当 quote，按固定节奏吐 JSON 分片。"""
    user = messages[-1].content
    match = re.search(r'<evidence id="S1">\n\[[^\]]*\] ([^\n]{6,40})', user)
    quote = match.group(1).strip() if match else ""
    answer = f"档案里写着：{quote} [S1]。"
    body = json.dumps(
        {"answer_md": answer, "citations": [{"h": "S1", "quote": quote}]},
        ensure_ascii=False,
    )
    size = max(1, len(body) // DECODE_TOKENS)
    for index in range(0, len(body), size):
        time.sleep(DECODE_DELAY_S)
        yield body[index : index + size]


def _patch_fake() -> None:
    from app.models.ollama import ModelUnavailable, OllamaClient

    def _no_embed(self: Any, texts: list[str], dims: int | None = None) -> list[list[float]]:
        raise ModelUnavailable("latency harness: embed disabled")

    OllamaClient.chat_stream = _fake_chat_stream  # type: ignore[method-assign]
    OllamaClient.embed = _no_embed  # type: ignore[method-assign]


def _measure(db: Any, member: Any, question: str) -> tuple[float | None, float, str]:
    """跑一次流式问答，返回 (首字毫秒, 总耗时毫秒, intent)。"""
    from app.qa.graph import stream_ask

    started = time.perf_counter()
    first: float | None = None
    intent = "none"
    for event, data in stream_ask(db, member, question, member_scope="self"):
        if event == "token" and first is None:
            first = (time.perf_counter() - started) * 1000
        elif event == "result":
            intent = data.intent
    total = (time.perf_counter() - started) * 1000
    return first, total, intent


def _pick_question(db: Any, member: Any) -> tuple[str, float, float, str] | None:
    for question in CANDIDATES:
        first, total, intent = _measure(db, member, question)
        if first is not None:
            return question, first, total, intent
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="首字 / 端到端延迟评测")
    parser.add_argument("--runs", type=int, default=20, help="重复次数（默认 20）")
    parser.add_argument("--question", help="指定问题；默认自动挑一个会命中证据的")
    parser.add_argument("--real", action="store_true", help="用真模型，不替换 chat_stream")
    parser.add_argument("--gate", action="store_true", help="超过阈值时退出码 1")
    args = parser.parse_args(argv)

    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    if not args.real:
        _patch_fake()

    eval_db = os.environ.get("FHK_EVAL_DB_URL") or os.environ.get("FHK_TEST_DB_URL")
    if eval_db:
        os.environ["FHK_DB_URL"] = eval_db
    else:
        print("[warn] 未设置 FHK_TEST_DB_URL，将用当前 FHK_DB_URL")

    import eval.corpus as corpus
    from app.core.db import get_session_factory
    from app.store.models import Member
    from eval import runner

    factory = get_session_factory()
    with factory() as db:
        try:
            runner._seed(db, corpus)  # 复用评测语料，避免另造一份
        except Exception as exc:  # noqa: BLE001 — 数据库不可达时给可读提示
            print(f"[skip] 评测库不可用：{type(exc).__name__}", file=sys.stderr)
            return 2
        member = db.get(Member, corpus.MEMBERS[0].id)
        if member is None:
            print("[skip] 语料成员未落库", file=sys.stderr)
            return 2

        question = args.question
        first, total = 0.0, 0.0
        if question is None:
            picked = _pick_question(db, member)
            if picked is None:
                print("[skip] 没有可命中的叙述题，先跑 python -m eval.runner 确认语料", file=sys.stderr)
                return 2
            question, first, total, _intent = picked
            print(f"question: {question}（探测一次：首字 {first:.0f}ms 总计 {total:.0f}ms）")

        ttfts: list[float] = []
        totals: list[float] = []
        intents: list[str] = []
        for _ in range(max(args.runs, 1)):
            first, total, intent = _measure(db, member, question)
            if first is not None:
                ttfts.append(first)
            totals.append(total)
            intents.append(intent)

    if not ttfts:
        print("[skip] 全部运行都没有 token 事件（检索未命中或模型不可用）", file=sys.stderr)
        return 2

    metrics = {
        "ttft_ms": {
            "p50": _percentile(ttfts, 0.50),
            "p95": _percentile(ttfts, 0.95),
            "max": round(max(ttfts), 1),
        },
        "total_ms": {
            "p50": _percentile(totals, 0.50),
            "p95": _percentile(totals, 0.95),
            "max": round(max(totals), 1),
        },
    }
    report = {
        "mode": "real" if args.real else "fake-llm",
        "question": question,
        "runs": len(totals),
        "token_runs": len(ttfts),
        "intents": sorted(set(intents)),
        "metrics": metrics,
        "thresholds": {"ttft_p95_ms": TTFT_LIMIT_MS, "total_p95_ms": TOTAL_LIMIT_MS},
    }
    problems: list[str] = []
    if metrics["ttft_ms"]["p95"] > TTFT_LIMIT_MS:
        problems.append(f"ttft_p95 {metrics['ttft_ms']['p95']}ms > {TTFT_LIMIT_MS}ms")
    if metrics["total_ms"]["p95"] > TOTAL_LIMIT_MS:
        problems.append(f"total_p95 {metrics['total_ms']['p95']}ms > {TOTAL_LIMIT_MS}ms")
    report["passed"] = not problems
    report["generated_at"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    REPORTS.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print(f"report: {REPORT_PATH.relative_to(ROOT)}")
    if problems:
        print("GATE FAILED: " + "; ".join(problems), file=sys.stderr)
        return 1 if args.gate else 0
    print("gate: ok" if args.gate else "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
