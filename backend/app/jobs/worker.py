"""独立 worker：认领 job 并执行，同时定期触发展开提醒。

用法：
  python -m app.jobs.worker          # 常驻，每 FHK_JOB_POLL_INTERVAL 秒轮询
  python -m app.jobs.worker --once   # 只跑一轮（测试 / cron）
"""

from __future__ import annotations

import argparse
import logging
import time
from datetime import UTC, datetime

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import get_session_factory
from app.core.logging import configure_logging
from app.jobs.handlers import run_job
from app.jobs.queue import claim, requeue_stale
from app.schedule import sweep
from app.store.models import Household

logger = logging.getLogger("app.jobs.worker")

SWEEP_INTERVAL_S = 30.0


def run_once(db) -> bool:
    """认领并执行一条任务；没有任务返回 False。"""
    job = claim(db)
    if job is None:
        return False
    logger.info("job start id=%s kind=%s attempt=%s", job.id, job.kind, job.attempts)
    run_job(db, job)
    return True


def sweep_all(db) -> None:
    now = datetime.now(UTC)
    for household_id in db.scalars(select(Household.id)):
        try:
            sweep(db, household_id, now)
        except Exception:  # noqa: BLE001 — 单个家庭失败不影响其他家庭
            db.rollback()
            logger.exception("reminder sweep failed household=%s", household_id)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="hotpot 健康家后台 worker")
    parser.add_argument("--once", action="store_true", help="只处理当前队列后退出")
    args = parser.parse_args(argv)

    settings = get_settings()
    configure_logging(settings.log_level)
    factory = get_session_factory()

    with factory() as db:
        requeue_stale(db)

    if args.once:
        with factory() as db:
            worked = run_once(db)
            sweep_all(db)
        logger.info("worker once done worked=%s", worked)
        return 0

    logger.info("worker ready poll=%ss", settings.job_poll_interval)
    last_sweep = 0.0
    while True:
        with factory() as db:
            worked = run_once(db)
            if time.monotonic() - last_sweep >= SWEEP_INTERVAL_S:
                sweep_all(db)
                last_sweep = time.monotonic()
        if not worked:
            time.sleep(settings.job_poll_interval)


if __name__ == "__main__":
    raise SystemExit(main())
