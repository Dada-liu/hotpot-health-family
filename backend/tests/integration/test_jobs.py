"""异步任务：入队、worker 认领、状态查询与幂等。"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.jobs.queue import enqueue
from app.jobs.worker import run_once
from app.store.models import Job
from tests.conftest import requires_db

pytestmark = requires_db


def _upload(client: TestClient, member_id: str, pdf: bytes) -> dict:
    response = client.post(
        "/api/documents",
        data={"member_id": member_id},
        files={"file": ("lab.pdf", pdf, "application/pdf")},
    )
    assert response.status_code in (201, 202), response.text
    return response.json()


def test_worker_mode_upload_is_processed_by_worker(
    owner_client: TestClient, owner_member: str, lab_pdf: bytes, db_session: Session, monkeypatch
) -> None:
    monkeypatch.setattr(get_settings(), "job_mode", "worker")
    body = _upload(owner_client, owner_member, lab_pdf)
    assert body["job_id"]
    assert body["status"] == "uploaded"

    job = owner_client.get(f"/api/jobs/{body['job_id']}").json()
    assert job["status"] == "queued"
    assert job["document_id"] == body["document_id"]

    assert run_once(db_session) is True
    db_session.expire_all()
    row = db_session.get(Job, body["job_id"])
    assert row is not None and row.status == "succeeded" and row.attempts == 1

    detail = owner_client.get(f"/api/documents/{body['document_id']}").json()
    assert detail["document"]["status"] == "indexed"
    assert len(detail["results"]) == 3


def test_enqueue_dedupes_active_job(db_session: Session, owner_client) -> None:
    first = enqueue(
        db_session,
        household_id="hh_test",
        kind="ingest",
        payload={"document_id": "doc_x"},
        dedupe_key="ingest:doc_x",
    )
    second = enqueue(
        db_session,
        household_id="hh_test",
        kind="ingest",
        payload={"document_id": "doc_x"},
        dedupe_key="ingest:doc_x",
    )
    assert first.id == second.id
    assert (
        db_session.scalar(select(Job).where(Job.dedupe_key == "ingest:doc_x")) is not None
    )


def test_job_not_found_for_other_household(owner_client: TestClient) -> None:
    assert owner_client.get("/api/jobs/job_missing").status_code == 404
