"""任务入队、认领与状态流转。

认领用 `FOR UPDATE SKIP LOCKED`，多 worker 同时跑不会拿到同一条。
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.ids import new_id
from app.store.models import Job

logger = logging.getLogger(__name__)

STALE_AFTER = timedelta(minutes=10)


def enqueue(
    db: Session,
    *,
    household_id: str,
    kind: str,
    payload: dict,
    dedupe_key: str | None = None,
    delay_s: float = 0,
    max_attempts: int | None = None,
) -> Job:
    """入队；同 kind + dedupe_key 已有排队/执行中的任务时直接返回它。"""
    if dedupe_key:
        existing = db.scalar(
            select(Job).where(
                Job.kind == kind,
                Job.dedupe_key == dedupe_key,
                Job.status.in_(("queued", "running")),
            )
        )
        if existing is not None:
            return existing
    now = datetime.now(UTC)
    job = Job(
        id=new_id("job"),
        household_id=household_id,
        kind=kind,
        dedupe_key=dedupe_key,
        payload=payload,
        status="queued",
        attempts=0,
        max_attempts=max_attempts or get_settings().job_max_attempts,
        run_after=now + timedelta(seconds=delay_s),
    )
    db.add(job)
    try:
        db.commit()
    except IntegrityError:
        # 并发入队撞上部分唯一索引：回滚后复用已有的那条。
        db.rollback()
        if dedupe_key:
            existing = db.scalar(
                select(Job).where(
                    Job.kind == kind,
                    Job.dedupe_key == dedupe_key,
                    Job.status.in_(("queued", "running")),
                )
            )
            if existing is not None:
                return existing
        raise
    return job


def claim(db: Session) -> Job | None:
    """认领一条到期任务，标 running。"""
    now = datetime.now(UTC)
    job = db.scalar(
        select(Job)
        .where(Job.status == "queued", Job.run_after <= now)
        .order_by(Job.run_after, Job.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job is None:
        return None
    job.status = "running"
    job.locked_at = now
    job.attempts += 1
    db.commit()
    return job


def finish(db: Session, job: Job, *, ok: bool, error_code: str | None = None) -> None:
    """成功落 succeeded；失败按 attempts 决定重排队还是 failed。"""
    now = datetime.now(UTC)
    job.locked_at = None
    if ok:
        job.status = "succeeded"
        job.error_code = None
    elif job.attempts < job.max_attempts:
        job.status = "queued"
        job.error_code = error_code
        job.run_after = now + timedelta(seconds=2**job.attempts)
        logger.warning("job retry id=%s attempts=%s code=%s", job.id, job.attempts, error_code)
    else:
        job.status = "failed"
        job.error_code = error_code
        logger.error("job failed id=%s code=%s", job.id, error_code)
    db.commit()


def requeue_stale(db: Session) -> int:
    """worker 崩溃留下的 running 任务：超时后放回队列。"""
    cutoff = datetime.now(UTC) - STALE_AFTER
    stale = list(
        db.scalars(
            select(Job).where(Job.status == "running", Job.locked_at < cutoff)
        )
    )
    for job in stale:
        job.status = "queued"
        job.locked_at = None
        job.run_after = datetime.now(UTC)
    if stale:
        db.commit()
        logger.warning("requeued %d stale jobs", len(stale))
    return len(stale)
