"""检索：结构化指标查询 + 文本块字面召回（pg_trgm）。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ingest.analyte import AnalyteDict
from app.store.models import Chunk, LabResult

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
    db: Session, household_id: str, member_id: str, question: str, limit: int = 20
) -> list[ChunkHit]:
    terms = _terms(question, AnalyteDict.load(db))
    stmt = select(Chunk).where(
        Chunk.household_id == household_id,
        Chunk.member_id == member_id,
        Chunk.is_current.is_(True),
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


def lab_rows(
    db: Session, household_id: str, member_id: str, analyte_ids: list[str], limit: int = 20
) -> list[LabResult]:
    if not analyte_ids:
        return []
    stmt = (
        select(LabResult)
        .where(
            LabResult.household_id == household_id,
            LabResult.member_id == member_id,
            LabResult.analyte_id.in_(analyte_ids),
            LabResult.review_status != "rejected",
        )
        .order_by(LabResult.measured_at.asc().nullslast(), LabResult.created_at.asc())
        .limit(limit)
    )
    return list(db.scalars(stmt))
