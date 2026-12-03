"""向量重建：嵌入模型更换后，后台分批重嵌全部 chunk 并更新 model_rev。

状态保存在进程内存（单进程部署，重启后回到 idle；未完成的 chunk 由
model_rev 过滤继续排除在 dense 之外，重新触发即可）。同一家庭同一时间只允许
一个任务；重嵌期间 dense 检索只用 model_rev 匹配的 chunk，不混用旧向量。
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, replace

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_session_factory
from app.core.errors import AppError
from app.store.models import Chunk

logger = logging.getLogger(__name__)


@dataclass
class ReindexState:
    state: str = "idle"  # idle | running | done | failed
    total: int = 0
    done: int = 0
    error: str | None = None


_states: dict[str, ReindexState] = {}
_lock = threading.Lock()


def stale_chunk_count(db: Session, household_id: str, embed_model: str) -> int:
    """model_rev 落后或缺向量的当前 chunk 数；>0 时页面提示"需重建索引"。"""
    return db.scalar(
        select(func.count())
        .select_from(Chunk)
        .where(
            Chunk.household_id == household_id,
            Chunk.is_current.is_(True),
            (Chunk.model_rev != embed_model) | Chunk.dense.is_(None),
        )
    ) or 0


def get_status(household_id: str) -> ReindexState:
    with _lock:
        return replace(_states.get(household_id, ReindexState()))


def start(household_id: str) -> ReindexState:
    """启动后台重建；已在运行则 409。"""
    with _lock:
        current = _states.get(household_id)
        if current is not None and current.state == "running":
            raise AppError("reindex_running", "重建索引正在进行中，请等待完成", status_code=409)
        state = ReindexState(state="running")
        _states[household_id] = state
    thread = threading.Thread(target=_run, args=(household_id, state), daemon=True)
    thread.start()
    return replace(state)


def _update(household_id: str, **changes: object) -> None:
    with _lock:
        state = _states[household_id]
        for key, value in changes.items():
            setattr(state, key, value)


def _run(household_id: str, state: ReindexState) -> None:
    from app.models.ollama import get_client_for
    from app.settings.service import load_config

    session = get_session_factory()()
    try:
        cfg = load_config(session, household_id)
        embed = cfg.values.embed
        chunks = list(
            session.scalars(
                select(Chunk)
                .where(
                    Chunk.household_id == household_id,
                    Chunk.is_current.is_(True),
                    (Chunk.model_rev != embed.model) | Chunk.dense.is_(None),
                )
                .order_by(Chunk.id)
            )
        )
        _update(household_id, total=len(chunks))
        client = get_client_for(cfg)
        for start_at in range(0, len(chunks), embed.batch_size):
            batch = chunks[start_at : start_at + embed.batch_size]
            vectors = client.embed([chunk.text for chunk in batch], dims=1024)
            for chunk, vector in zip(batch, vectors, strict=True):
                if len(vector) != 1024:
                    raise ValueError(f"embed 维度 {len(vector)} 与 vector(1024) 不一致")
                chunk.dense = vector
                chunk.model_rev = embed.model
            session.commit()
            _update(household_id, done=start_at + len(batch))
        _update(household_id, state="done")
        logger.info("reindex done household=%s total=%s", household_id, len(chunks))
    except Exception as exc:  # noqa: BLE001 — 失败落状态，页面可重试
        session.rollback()
        logger.exception("reindex failed household=%s", household_id)
        _update(household_id, state="failed", error=type(exc).__name__)
    finally:
        session.close()
