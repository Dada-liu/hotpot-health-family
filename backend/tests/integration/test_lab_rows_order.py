"""结构化取数顺序：limit 截断必须保留最新记录（docs/05 第 3 节）。"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.retrieve.search import lab_rows
from app.store.models import Analyte, Document, Household, LabResult
from tests.conftest import requires_db


@requires_db
def test_lab_rows_keeps_newest_when_truncated(
    db_session: Session, owner_client, owner_member: str
) -> None:
    household = db_session.query(Household).first()
    assert household is not None
    analyte = db_session.scalar(select(Analyte).where(Analyte.name_cn == "肌酐"))
    assert analyte is not None
    document = Document(
        id="doc_order_test",
        household_id=household.id,
        member_id=owner_member,
        doc_type="lab_report",
        status="indexed",
        sha256="0" * 64,
        mime="application/pdf",
        file_path="/tmp/order-test.pdf",
        file_size=1,
    )
    db_session.add(document)
    start = date(2020, 1, 1)
    for offset in range(25):
        db_session.add(
            LabResult(
                id=f"lr_order_{offset:02d}",
                household_id=household.id,
                member_id=owner_member,
                document_id=document.id,
                page_no=1,
                analyte_id=analyte.id,
                analyte_name=analyte.name_cn,
                value_text=str(80 + offset),
                value_num=float(80 + offset),
                unit="μmol/L",
                ref_low=57.0,
                ref_high=97.0,
                flag="high" if offset > 17 else "normal",
                measured_at=start + timedelta(days=offset * 30),
                confidence=0.8,
                review_status="pending",
                source_text="肌酐",
            )
        )
    db_session.commit()

    rows = lab_rows(db_session, household.id, owner_member, [analyte.id], limit=20)

    assert len(rows) == 20
    # 25 条里最新的是第 25 条（2022-01-01），升序 limit 会把它挤掉。
    assert max(row.measured_at for row in rows if row.measured_at) == start + timedelta(days=24 * 30)
