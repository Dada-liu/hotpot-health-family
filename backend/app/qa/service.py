"""问答编排：守卫 → 路由（结构化 / 叙述）→ 证据 → 答案 → 引用校验。"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.ingest.analyte import AnalyteDict
from app.qa import guard
from app.retrieve.search import ChunkHit, doc_label, lab_rows, lexical_hits
from app.store.models import Document, LabResult, Member

FLAG_TEXT = {
    "high": "高于参考范围",
    "low": "低于参考范围",
    "normal": "在参考范围内",
    "unknown": "没标注参考范围",
}
DISCLAIMER = "以上是档案原文与数值的整理，不构成医疗建议。"


@dataclass
class Citation:
    handle: str
    kind: str
    document_id: str
    page_no: int
    bbox: list[float] | None
    title: str
    snippet: str


@dataclass
class Answer:
    intent: str
    answer: str
    citations: list[Citation] = field(default_factory=list)
    risk: str | None = None
    note: str | None = None
    degraded: bool = False
    latency_ms: int = 0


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


def _add_lab_citation(db: Session, row: LabResult, handle: str, cache: dict[str, str]) -> Citation:
    return Citation(
        handle=handle,
        kind="lab",
        document_id=row.document_id,
        page_no=row.page_no,
        bbox=list(row.bbox) if row.bbox else None,
        title=_doc_title(db, row.document_id, cache),
        snippet=row.source_text,
    )


def _add_chunk_citation(hit: ChunkHit, handle: str) -> Citation:
    chunk = hit.chunk
    return Citation(
        handle=handle,
        kind="chunk",
        document_id=chunk.document_id,
        page_no=chunk.page_no,
        bbox=list(chunk.bbox) if chunk.bbox else None,
        title=doc_label(chunk.doc_type, chunk.doc_date, chunk.org),
        snippet=chunk.text[:160],
    )


def _structured_answer(db: Session, rows: list[LabResult]) -> Answer:
    cache: dict[str, str] = {}
    citations: list[Citation] = []
    groups: dict[str, list[LabResult]] = {}
    for row in rows:
        groups.setdefault(row.analyte_name, []).append(row)

    sentences: list[str] = []
    pending = False
    for name, items in list(groups.items())[:2]:
        items.sort(key=lambda r: (r.measured_at is None, r.measured_at))
        earliest, latest = items[0], items[-1]
        if latest.review_status == "pending":
            pending = True

        ref = _range_text(latest)
        handle = f"S{len(citations) + 1}"
        citations.append(_add_lab_citation(db, latest, handle, cache))
        latest_date = latest.measured_at.isoformat() if latest.measured_at else "日期未填"
        sentence = (
            f"「{name}」共 {len(items)} 次记录，最近一次 {latest_date} 为 "
            f"{latest.value_text} {latest.unit or ''}（{ref}），{FLAG_TEXT.get(latest.flag, '')}"
            f"[{handle}]"
        ).replace("（）", "")
        if len(items) > 1:
            early_date = earliest.measured_at.isoformat() if earliest.measured_at else "日期未填"
            handle2 = f"S{len(citations) + 1}"
            citations.append(_add_lab_citation(db, earliest, handle2, cache))
            delta = None
            if latest.value_num is not None and earliest.value_num is not None:
                delta = latest.value_num - earliest.value_num
            delta_text = f"，变化 {delta:+.1f}".rstrip("0").rstrip(".") if delta is not None else ""
            sentence += (
                f"；最早一次 {early_date} 为 {earliest.value_text} {earliest.unit or ''}"
                f"[{handle2}]{delta_text}"
            )
        sentences.append(sentence)

    answer = "档案里的记录：" + "；".join(sentences) + "。"
    note = "其中标注为待确认的数值来自自动识别，建议核对原报告。" if pending else None
    return Answer(
        intent="structured",
        answer=answer + DISCLAIMER,
        citations=citations,
        note=note,
        degraded=True,
    )


def _sentences(text: str, terms: list[str]) -> list[str]:
    parts = re.split(r"[。；;\n]", text)
    picked = [part.strip() for part in parts if part.strip() and any(t in part for t in terms)]
    if picked:
        return picked[:2]
    head = parts[0].strip() if parts else text.strip()
    return [head[:120]] if head else []


def _narrative_answer(db: Session, hits: list[ChunkHit]) -> Answer:
    citations: list[Citation] = []
    pieces: list[str] = []
    for hit in hits[:3]:
        handle = f"S{len(citations) + 1}"
        citations.append(_add_chunk_citation(hit, handle))
        for sentence in _sentences(hit.chunk.text, hit.matched_terms)[:1]:
            pieces.append(
                f"《{citations[-1].title}》第 {hit.chunk.page_no} 页：「{sentence}」[{handle}]"
            )

    answer = "在档案里找到这些原文：" + "；".join(pieces) + "。" + DISCLAIMER
    return Answer(intent="narrative", answer=answer, citations=citations, degraded=True)


def _refusal(result: guard.GuardResult, question: str) -> Answer:
    risk_intent = {
        "emergency": "refuse_emergency",
        "diagnosis": "refuse_diagnosis",
        "medication": "refuse_medication",
        "legal": "refuse_legal",
        "third_party": "refuse_third_party",
    }[result.risk]
    return Answer(intent=risk_intent, answer=result.answer, risk=result.risk, note=result.advice)


def ask(db: Session, member: Member, question: str) -> Answer:
    started = time.perf_counter()
    question = question.strip()

    blocked = guard.check(question)
    if blocked is not None:
        answer = _refusal(blocked, question)
        answer.latency_ms = int((time.perf_counter() - started) * 1000)
        return answer

    dictionary = AnalyteDict.load(db)
    analytes = dictionary.find_question_analytes(question)
    if analytes:
        rows = lab_rows(db, member.household_id, member.id, [item.id for item in analytes])
        if rows:
            answer = _structured_answer(db, rows)
            answer.latency_ms = int((time.perf_counter() - started) * 1000)
            return answer

    hits = lexical_hits(db, member.household_id, member.id, question)
    if not hits:
        answer = Answer(
            intent="no_answer",
            answer="档案里没有找到相关资料。可以先导入对应的体检报告或化验单，再问一次。",
            degraded=True,
        )
        answer.latency_ms = int((time.perf_counter() - started) * 1000)
        return answer

    answer = _narrative_answer(db, hits)
    answer.latency_ms = int((time.perf_counter() - started) * 1000)
    return answer
