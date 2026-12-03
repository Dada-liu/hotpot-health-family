"""审计写入。

调用方负责提交事务；本模块只 add，不 commit，保证审计与业务动作尽量同事务。
detail 只能放 id、计数、字段名、状态等元数据，不得放正文、姓名、数值或问题原文。
"""

from __future__ import annotations

from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.store.models import AuditLog


def record(
    db: Session,
    *,
    action: str,
    household_id: str | None = None,
    actor_id: str | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    detail: dict[str, Any] | None = None,
    request: Request | None = None,
) -> None:
    ip = None
    if request is not None and request.client is not None:
        ip = request.client.host[:45]
    db.add(
        AuditLog(
            household_id=household_id,
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            detail=detail or {},
            ip=ip,
        )
    )
