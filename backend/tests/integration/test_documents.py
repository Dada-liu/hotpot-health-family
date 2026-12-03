"""M1 文档链路：上传 → 解析/抽取 → 待确认 → 原文 → 删除。"""

from __future__ import annotations

from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.store.models import Document, LabResult
from tests.conftest import make_lab_pdf, requires_db

pytestmark = requires_db


def _upload(client: TestClient, member_id: str, data: bytes, name: str = "lab.pdf") -> dict:
    response = client.post(
        "/api/documents",
        data={"member_id": member_id},
        files={"file": (name, data, "application/pdf")},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_upload_parses_lab_rows(
    owner_client: TestClient, owner_member: str, lab_pdf: bytes
) -> None:
    payload = _upload(owner_client, owner_member, lab_pdf)
    assert payload["duplicate"] is False
    document = payload["document"]
    assert document["status"] == "indexed"
    assert document["doc_type"] == "lab_report"
    assert document["page_count"] == 1
    assert document["review_status"] == "pending"

    detail = owner_client.get(f"/api/documents/{document['id']}").json()
    names = {item["analyte_name"] for item in detail["results"]}
    assert {"肌酐", "总胆固醇", "空腹血糖"} <= names
    assert detail["pending_count"] == 3

    creatinine = next(item for item in detail["results"] if item["analyte_name"] == "肌酐")
    assert creatinine["value_num"] == 112.0
    assert creatinine["ref_low"] == 57.0
    assert creatinine["ref_high"] == 97.0
    assert creatinine["flag"] == "high"
    assert creatinine["unit"] == "μmol/L"
    assert creatinine["bbox"] is not None

    # mmol/L 里的 L 不能被当成「偏低」标记
    glucose = next(item for item in detail["results"] if item["analyte_name"] == "空腹血糖")
    assert glucose["flag"] == "normal"


def test_upload_without_reference_range_is_unknown(
    owner_client: TestClient, owner_member: str
) -> None:
    """原文没印参考区间时不得用词典默认值回填，flag 必须是 unknown。"""
    pdf = make_lab_pdf(
        lines=[
            "项目                结果        单位",
            "肌酐                112         μmol/L",
        ]
    )
    payload = _upload(owner_client, owner_member, pdf)
    detail = owner_client.get(f"/api/documents/{payload['document_id']}").json()
    creatinine = next(item for item in detail["results"] if item["analyte_name"] == "肌酐")

    assert creatinine["value_num"] == 112.0
    assert creatinine["ref_low"] is None
    assert creatinine["ref_high"] is None
    assert creatinine["flag"] == "unknown"
    assert creatinine["unit"] == "μmol/L"


def test_duplicate_upload_returns_existing(
    owner_client: TestClient, owner_member: str, lab_pdf: bytes
) -> None:
    first = _upload(owner_client, owner_member, lab_pdf)
    second = owner_client.post(
        "/api/documents",
        data={"member_id": owner_member},
        files={"file": ("again.pdf", lab_pdf, "application/pdf")},
    )
    assert second.status_code == 200
    body = second.json()
    assert body["duplicate"] is True
    assert body["document_id"] == first["document_id"]


def test_upload_rejects_unsupported_and_oversize(
    owner_client: TestClient, owner_member: str
) -> None:
    bad = owner_client.post(
        "/api/documents",
        data={"member_id": owner_member},
        files={"file": ("a.txt", b"hello", "text/plain")},
    )
    assert bad.status_code == 415

    fake = owner_client.post(
        "/api/documents",
        data={"member_id": owner_member},
        files={"file": ("a.pdf", b"not a pdf", "application/pdf")},
    )
    assert fake.status_code == 415
    assert fake.json()["error"]["code"] == "unsupported_media"

    many = pymupdf.open()
    for _ in range(301):
        many.new_page()
    too_many = owner_client.post(
        "/api/documents",
        data={"member_id": owner_member},
        files={"file": ("many.pdf", many.tobytes(), "application/pdf")},
    )
    many.close()
    assert too_many.status_code == 413
    assert too_many.json()["error"]["code"] == "file_too_large"


def test_scanned_pdf_goes_needs_review(
    owner_client: TestClient, owner_member: str, blank_pdf: bytes
) -> None:
    payload = _upload(owner_client, owner_member, blank_pdf, "scan.pdf")
    assert payload["document"]["status"] == "needs_review"
    assert payload["document"]["error_code"] == "need_ocr"


def test_patch_result_and_confirm(owner_client: TestClient, uploaded_doc: dict) -> None:
    document_id = uploaded_doc["document_id"]
    detail = owner_client.get(f"/api/documents/{document_id}").json()
    target = next(item for item in detail["results"] if item["analyte_name"] == "总胆固醇")

    patched = owner_client.patch(
        f"/api/documents/{document_id}/results/{target['id']}",
        json={"value_text": "5.0"},
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["value_num"] == 5.0
    assert body["flag"] == "normal"

    cleared = owner_client.patch(
        f"/api/documents/{document_id}/results/{target['id']}",
        json={"ref_low": None, "ref_high": None},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["flag"] == "unknown"

    confirmed = owner_client.post(f"/api/documents/{document_id}/confirm")
    assert confirmed.status_code == 200
    assert confirmed.json()["pending_count"] == 0
    assert confirmed.json()["document"]["review_status"] == "confirmed"
    assert all(item["review_status"] == "confirmed" for item in confirmed.json()["results"])


def test_file_download_and_hard_delete(
    owner_client: TestClient, uploaded_doc: dict, lab_pdf: bytes, db_session: Session
) -> None:
    document_id = uploaded_doc["document_id"]
    document = db_session.get(Document, document_id)
    assert document is not None
    member_id = document.member_id
    stored_file = Path(document.file_path)
    assert stored_file.exists()
    original = owner_client.get(f"/api/documents/{document_id}/file")
    assert original.status_code == 200
    assert original.headers["content-type"] == "application/pdf"
    assert original.content == lab_pdf

    removed = owner_client.delete(f"/api/documents/{document_id}")
    assert removed.status_code == 204
    assert owner_client.get(f"/api/documents/{document_id}").status_code == 404
    assert owner_client.get("/api/documents").json() == []

    db_session.expire_all()
    assert db_session.get(Document, document_id) is None
    assert (
        db_session.scalar(
            select(func.count()).select_from(LabResult).where(LabResult.document_id == document_id)
        )
        == 0
    )
    assert not stored_file.exists()

    # 删除后概览不能再从已删文档里读指标。
    overview = owner_client.get(f"/api/members/{member_id}/overview").json()
    assert overview["latest"] == []
    assert overview["series"] == []
    assert overview["pending_count"] == 0

    answer = owner_client.post(
        "/api/qa/ask",
        json={"member_id": member_id, "question": "肌酐是多少"},
    ).json()
    assert answer["intent"] == "no_answer"


def test_page_image_renders(owner_client: TestClient, uploaded_doc: dict) -> None:
    document_id = uploaded_doc["document_id"]
    page = owner_client.get(f"/api/documents/{document_id}/pages/1.png")
    assert page.status_code == 200
    assert page.headers["content-type"] == "image/png"
    assert page.content.startswith(b"\x89PNG")

    outside = owner_client.get(f"/api/documents/{document_id}/pages/2.png")
    assert outside.status_code == 404


def test_documents_are_member_scoped(
    owner_client: TestClient, uploaded_doc: dict, member_user: dict
) -> None:
    other = TestClient(owner_client.app)
    login = other.post(
        "/api/auth/login",
        json={"email": member_user["email"], "password": member_user["password"]},
    )
    assert login.status_code == 200, login.text
    other.headers.update({"X-CSRF-Token": login.json()["csrf_token"]})

    assert other.get("/api/documents").json() == []
    assert other.get(f"/api/documents/{uploaded_doc['document_id']}").status_code == 404
    own = other.get(f"/api/documents?member_id={member_user['member_id']}").json()
    assert own == []


def test_member_can_delete_own_document(
    owner_client: TestClient, member_user: dict, lab_pdf: bytes
) -> None:
    uploaded = owner_client.post(
        "/api/documents",
        data={"member_id": member_user["member_id"]},
        files={"file": ("own.pdf", lab_pdf, "application/pdf")},
    )
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()["document_id"]

    other = TestClient(owner_client.app)
    login = other.post(
        "/api/auth/login",
        json={"email": member_user["email"], "password": member_user["password"]},
    )
    assert login.status_code == 200, login.text
    other.headers.update({"X-CSRF-Token": login.json()["csrf_token"]})

    assert other.delete(f"/api/documents/{document_id}").status_code == 204
