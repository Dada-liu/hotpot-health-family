"""健康检查：进程存活 + 数据库可达。"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import get_engine

router = APIRouter(tags=["system"])


@router.get("/healthz")
def healthz() -> JSONResponse:
    db_status = "ok"
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - 健康检查要把任何故障转成 503
        db_status = "unavailable"

    body = {
        "status": "ok" if db_status == "ok" else "degraded",
        "db": db_status,
        "version": get_settings().version,
        "time": datetime.now(UTC).isoformat(),
    }
    return JSONResponse(status_code=200 if db_status == "ok" else 503, content=body)
