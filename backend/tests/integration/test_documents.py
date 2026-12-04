"""M1 文档链路：上传 → 解析/抽取 → 待确认 → 原文 → 删除。"""

from __future__ import annotations

from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.store.models import Document, IngestRun, LabResult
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


def test_delete_goes_to_trash_and_can_be_purged(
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

    # 第一次删除只进回收站：原文仍可恢复，检索与列表都不再出现。
    removed = owner_client.delete(f"/api/documents/{document_id}")
    assert removed.status_code == 204
    assert owner_client.get(f"/api/documents/{document_id}").status_code == 404
    assert owner_client.get("/api/documents").json()["items"] == []
    db_session.expire_all()
    assert db_session.get(Document, document_id).deleted_at is not None
    assert stored_file.exists()

    trash = owner_client.get("/api/documents/trash").json()
    assert [item["id"] for item in trash] == [document_id]

    restored = owner_client.post(f"/api/documents/{document_id}/restore")
    assert restored.status_code == 200, restored.text
    assert restored.json()["document"]["id"] == document_id
    assert owner_client.get(f"/api/documents/{document_id}").status_code == 200

    # 再删一次并彻底删除：数据与文件都应消失。
    assert owner_client.delete(f"/api/documents/{document_id}").status_code == 204
    purged = owner_client.delete(f"/api/documents/{document_id}/purge")
    assert purged.status_code == 204, purged.text

    db_session.expire_all()
    assert db_session.get(Document, document_id) is None
    assert (
        db_session.scalar(
            select(func.count()).select_from(LabResult).where(LabResult.document_id == document_id)
        )
        == 0
    )
    assert not stored_file.exists()

    # 删除后概览不能再从回收站文档里读指标。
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

    assert other.get("/api/documents").json()["items"] == []
    assert other.get(f"/api/documents/{uploaded_doc['document_id']}").status_code == 404
    own = other.get(f"/api/documents?member_id={member_user['member_id']}").json()
    assert own["items"] == []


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


def test_document_filters_and_pagination(
    owner_client: TestClient, uploaded_doc: dict
) -> None:
    """FR-10：成员/类型/日期/关键词筛选与分页。"""
    keyword = owner_client.get("/api/documents?q=肌酐").json()
    assert keyword["total"] == 1
    assert keyword["items"][0]["id"] == uploaded_doc["document_id"]

    miss = owner_client.get("/api/documents?q=不存在的词").json()
    assert miss["total"] == 0
    assert miss["items"] == []

    typed = owner_client.get("/api/documents?doc_type=lab_report").json()
    assert typed["total"] == 1
    bad_type = owner_client.get("/api/documents?doc_type=nope")
    assert bad_type.status_code == 400

    future = owner_client.get("/api/documents?from=2999-01-01").json()
    assert future["total"] == 0
    bad_date = owner_client.get("/api/documents?from=2026-13-40")
    assert bad_date.status_code == 400

    paged = owner_client.get("/api/documents?page=1&size=1").json()
    assert paged["total"] == 1
    assert paged["size"] == 1
    assert len(paged["items"]) == 1


def test_reject_single_result_excludes_it_from_answers(
    owner_client: TestClient, uploaded_doc: dict, owner_member: str
) -> None:
    """FR-04：逐项忽略后，该指标不再进入结构化回答；恢复后回来。"""
    document_id = uploaded_doc["document_id"]
    detail = owner_client.get(f"/api/documents/{document_id}").json()
    target = next(item for item in detail["results"] if item["analyte_name"] == "肌酐")

    rejected = owner_client.patch(
        f"/api/documents/{document_id}/results/{target['id']}",
        json={"review_status": "rejected"},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["review_status"] == "rejected"
    assert rejected.json()["confirmed_by"] is not None

    answer = owner_client.post(
        "/api/qa/ask", json={"member_id": owner_member, "question": "肌酐是多少"}
    ).json()
    assert answer["intent"] == "no_answer"

    back = owner_client.patch(
        f"/api/documents/{document_id}/results/{target['id']}",
        json={"review_status": "pending"},
    )
    assert back.status_code == 200
    assert back.json()["review_status"] == "pending"
    assert back.json()["confirmed_by"] is None
    answer = owner_client.post(
        "/api/qa/ask", json={"member_id": owner_member, "question": "肌酐是多少"}
    ).json()
    assert answer["intent"] == "structured"


def test_patch_keeps_original_value_once(
    owner_client: TestClient, uploaded_doc: dict
) -> None:
    document_id = uploaded_doc["document_id"]
    detail = owner_client.get(f"/api/documents/{document_id}").json()
    target = next(item for item in detail["results"] if item["analyte_name"] == "空腹血糖")

    first = owner_client.patch(
        f"/api/documents/{document_id}/results/{target['id']}",
        json={"value_text": "5.1"},
    )
    assert first.status_code == 200
    assert first.json()["original_value"]["value_text"] == target["value_text"]
    assert first.json()["confirmed_by"] is not None

    second = owner_client.patch(
        f"/api/documents/{document_id}/results/{target['id']}",
        json={"value_text": "5.2"},
    )
    assert second.json()["original_value"]["value_text"] == target["value_text"]


def test_ingest_run_records_quality_metrics(
    owner_client: TestClient, uploaded_doc: dict, db_session: Session
) -> None:
    """docs/04 第 9 节：解析质量要落库，便于复盘。"""
    run = db_session.scalar(
        select(IngestRun).where(IngestRun.document_id == uploaded_doc["document_id"])
    )
    assert run is not None
    assert run.status == "indexed"
    assert run.page_count == 1
    assert run.char_count > 0
    assert run.lab_rows == 3
    assert run.avg_confidence is not None and run.avg_confidence > 0
    assert run.duration_ms >= 0
