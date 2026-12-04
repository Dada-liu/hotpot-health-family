"""异步任务状态查询。上传在 worker 模式下返回 202 + job_id，前端轮询这里。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.api.schemas import JobOut
from app.core.db import get_session
from app.core.errors import AppError
from app.store.models import AppUser, Document, Job

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=JobOut)
def get_job(
    job_id: str,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> JobOut:
    job = db.get(Job, job_id)
    if job is None or job.household_id != user.household_id:
        raise AppError("not_found", "任务不存在", status_code=404)
    document_id = job.payload.get("document_id")
    if user.role == "member" and document_id:
        document = db.get(Document, str(document_id))
        if document is None or document.member_id != user.member_id:
            raise AppError("not_found", "任务不存在", status_code=404)
    out = JobOut.model_validate(job)
    out.document_id = str(document_id) if document_id else None
    return out
