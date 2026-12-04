"""任务处理器。目前只有文档解析；后续提醒巡检也走这里。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from app.ingest.pipeline import ingest_document
from app.store.models import Document, Job


@dataclass
class JobResult:
    ok: bool
    error_code: str | None = None


def handle_ingest(db: Session, job: Job) -> JobResult:
    document_id = str(job.payload.get("document_id") or "")
    document = db.get(Document, document_id)
    if document is None:
        # 文档在排队期间被删除：任务视为完成，不再重试。
        return JobResult(ok=True)
    path = Path(document.file_path)
    if not path.exists():
        return JobResult(ok=False, error_code="file_missing")
    document = ingest_document(db, document, path.read_bytes())
    if document.status == "failed":
        return JobResult(ok=False, error_code=document.error_code or "parse_failed")
    return JobResult(ok=True)


HANDLERS = {"ingest": handle_ingest}


def run_job(db: Session, job: Job) -> JobResult:
    from app.jobs.queue import finish

    handler = HANDLERS.get(job.kind)
    if handler is None:
        finish(db, job, ok=False, error_code="unknown_job_kind")
        return JobResult(ok=False, error_code="unknown_job_kind")
    try:
        result = handler(db, job)
    except Exception as exc:  # noqa: BLE001 — 任务失败要落状态，不能打崩 worker
        db.rollback()
        result = JobResult(ok=False, error_code=type(exc).__name__[:40])
    finish(db, job, ok=result.ok, error_code=result.error_code)
    return result
