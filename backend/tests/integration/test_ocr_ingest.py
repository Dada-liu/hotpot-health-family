"""M3 OCR 集成测试：纯图片 PDF（无文本层）经 RapidOCR 出指标并走待确认。

需要真实 PostgreSQL 与可用的 rapidocr；不可用时跳过。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.ocr import ModelUnavailable, get_engine
from app.store.models import Document, DocumentPage, LabResult
from tests.conftest import make_scan_lab_pdf, requires_db

pytestmark = requires_db


def _ocr_available() -> bool:
    try:
        get_engine()
        return True
    except ModelUnavailable:
        return False


requires_ocr = pytest.mark.skipif(not _ocr_available(), reason="需要 rapidocr 可用")


@requires_ocr
def test_scan_pdf_extracts_lab_rows(
    owner_client: TestClient, owner_member: str, db_session: Session
) -> None:
    response = owner_client.post(
        "/api/documents",
        data={"member_id": owner_member},
        files={"file": ("scan.pdf", make_scan_lab_pdf(), "application/pdf")},
    )
    assert response.status_code == 201, response.text
    document_id = response.json()["document_id"]

    document = db_session.get(Document, document_id)
    assert document is not None
    assert document.status == "indexed", f"扫描件应能解析入库: {document.error_code}"
    assert document.review_status == "pending", "OCR 指标必须进待确认"

    page = db_session.get(DocumentPage, (document_id, 1))
    assert page is not None and page.route == "ocr"

    rows = (
        db_session.query(LabResult)
        .filter(LabResult.document_id == document_id, LabResult.analyte_id.is_not(None))
        .all()
    )
    assert len(rows) >= 3, f"OCR 应抽出至少 3 个指标，实际 {len(rows)}"
    assert all(row.review_status == "pending" for row in rows)

    assert page.width_pt > 0 and page.height_pt > 0
    for row in rows:
        assert row.bbox is not None
        x0, y0, x1, y1 = row.bbox
        assert x0 >= 0 and y0 >= 0, f"bbox 出界: {row.bbox}"
        assert x1 <= page.width_pt + 1 and y1 <= page.height_pt + 1, f"bbox 出界: {row.bbox}"
