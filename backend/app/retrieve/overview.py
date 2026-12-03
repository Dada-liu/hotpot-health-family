"""成员健康概览：最新值、趋势点、就诊时间线。"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.store.models import Document, LabResult, Member


def _sort_key(row: LabResult):
    return (row.measured_at is None, row.measured_at or row.created_at.date(), row.created_at)


def member_overview(db: Session, member: Member) -> dict:
    rows = list(
        db.scalars(
            select(LabResult)
            .join(Document, Document.id == LabResult.document_id)
            .where(
                LabResult.member_id == member.id,
                Document.deleted_at.is_(None),
                LabResult.review_status != "rejected",
            )
            .order_by(LabResult.measured_at.asc().nullslast(), LabResult.created_at.asc())
        )
    )
    rows.sort(key=_sort_key)

    latest: dict[str, LabResult] = {}
    for row in rows:
        latest[row.analyte_name] = row

    series: dict[str, dict] = {}
    for row in rows:
        if row.value_num is None or row.measured_at is None:
            continue
        bucket = series.setdefault(
            row.analyte_name,
            {
                "analyte_id": row.analyte_id or row.analyte_name,
                "analyte_name": row.analyte_name,
                "unit": row.unit,
                "ref_low": row.ref_low,
                "ref_high": row.ref_high,
                "points": [],
            },
        )
        bucket["points"].append(
            {
                "measured_at": row.measured_at,
                "value_num": row.value_num,
                "value_text": row.value_text,
                "flag": row.flag,
                "document_id": row.document_id,
            }
        )

    documents = list(
        db.scalars(
            select(Document)
            .where(Document.member_id == member.id, Document.deleted_at.is_(None))
            .order_by(Document.doc_date.desc().nullslast(), Document.created_at.desc())
            .limit(20)
        )
    )
    pending = db.scalar(
        select(func.count())
        .select_from(LabResult)
        .join(Document, Document.id == LabResult.document_id)
        .where(
            LabResult.member_id == member.id,
            Document.deleted_at.is_(None),
            LabResult.review_status == "pending",
        )
    )

    series_list = sorted(
        series.values(),
        key=lambda item: item["points"][-1]["measured_at"],
        reverse=True,
    )

    document_total = db.scalar(
        select(func.count())
        .select_from(Document)
        .where(Document.member_id == member.id, Document.deleted_at.is_(None))
    )

    return {
        "member_id": member.id,
        "name": member.name,
        "latest": [
            {
                "analyte_id": row.analyte_id,
                "analyte_name": row.analyte_name,
                "value_text": row.value_text,
                "value_num": row.value_num,
                "unit": row.unit,
                "ref_low": row.ref_low,
                "ref_high": row.ref_high,
                "flag": row.flag,
                "measured_at": row.measured_at,
                "document_id": row.document_id,
                "page_no": row.page_no,
            }
            for row in latest.values()
        ],
        "series": series_list[:12],
        "timeline": [
            {
                "document_id": doc.id,
                "doc_type": doc.doc_type,
                "doc_date": doc.doc_date,
                "org": doc.org,
                "status": doc.status,
                "review_status": doc.review_status,
            }
            for doc in documents
        ],
        "document_count": document_total or 0,
        "pending_count": pending or 0,
    }
