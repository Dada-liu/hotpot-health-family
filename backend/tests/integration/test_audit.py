"""审计写入的集成测试：登录、上传、删除、问答、设置。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.store.models import AuditLog


def _actions(db: Session) -> list[str]:
    return list(db.scalars(select(AuditLog.action)))


def test_bootstrap_and_upload_are_audited(
    owner_client, uploaded_doc, db_session: Session
) -> None:
    actions = _actions(db_session)
    assert "auth.bootstrap" in actions
    assert "document.upload" in actions


def test_delete_is_audited(owner_client, uploaded_doc, db_session: Session) -> None:
    document_id = uploaded_doc["document_id"]
    response = owner_client.delete(f"/api/documents/{document_id}")
    assert response.status_code == 204, response.text

    row = db_session.scalar(
        select(AuditLog).where(AuditLog.action == "document.delete")
    )
    assert row is not None
    assert row.target_id == document_id
    assert "content" not in (row.detail or {})


def test_failed_login_is_audited(owner_client, db_session: Session) -> None:
    response = owner_client.post(
        "/api/auth/login",
        json={"email": "owner@example.com", "password": "wrong-password"},
    )
    assert response.status_code == 401

    row = db_session.scalar(select(AuditLog).where(AuditLog.action == "auth.failed"))
    assert row is not None
    assert row.detail["reason"] == "bad_password"


def test_unknown_user_failure_is_audited_without_household(
    owner_client, db_session: Session
) -> None:
    response = owner_client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "whatever-123"},
    )
    assert response.status_code == 401

    row = db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "auth.failed",
            AuditLog.target_id.is_(None),
        )
    )
    assert row is not None
    assert row.household_id is None
    assert row.detail["reason"] == "unknown_user"


def test_qa_audit_does_not_store_question_text(
    owner_client, uploaded_doc, owner_member: str, db_session: Session
) -> None:
    response = owner_client.post(
        "/api/qa/ask",
        json={"member_id": owner_member, "question": "肌酐是多少？"},
    )
    assert response.status_code == 200, response.text

    row = db_session.scalar(select(AuditLog).where(AuditLog.action == "qa.ask"))
    assert row is not None
    assert "question" not in (row.detail or {})
    assert "肌酐是多少" not in str(row.detail)


def test_settings_change_is_audited(owner_client, db_session: Session) -> None:
    current = owner_client.get("/api/settings/models")
    assert current.status_code == 200, current.text
    body = current.json()
    config = body["config"]
    config["llm"]["temperature"] = 0.1

    response = owner_client.put(
        "/api/settings/models",
        json={"revision": body["revision"], "config": config},
    )
    assert response.status_code == 200, response.text

    row = db_session.scalar(
        select(AuditLog).where(AuditLog.action == "settings.model.update")
    )
    assert row is not None
    assert "llm" in row.detail["sections"]
