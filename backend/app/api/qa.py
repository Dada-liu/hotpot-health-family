"""问答接口：一次性 JSON + SSE 流式。

SSE 事件契约见 docs/05 第 6.4 节；生成按模型分片下发 token，校验改动正文时补发 reset。
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.deps import current_user, get_accessible_member
from app.api.schemas import AskIn, AskOut, CitationOut
from app.core.audit import record
from app.core.db import get_session, get_session_factory
from app.core.errors import AppError
from app.core.ids import new_id
from app.qa import dialog
from app.qa.service import Answer, ask
from app.store.models import AppUser, Conversation, Member, QaTrace

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/qa", tags=["qa"])

TRACE_RETENTION_DAYS = 30


def _scope_members(db: Session, user: AppUser, payload: AskIn) -> list[Member]:
    if payload.member_scope == "all":
        stmt = select(Member).where(
            Member.household_id == user.household_id, Member.deleted_at.is_(None)
        )
        if user.role == "member":
            stmt = stmt.where(Member.id == user.member_id)
        members = list(db.scalars(stmt.order_by(Member.created_at)))
        if not members:
            raise AppError("not_found", "成员不存在", status_code=404)
        return members
    assert payload.member_id is not None
    return [get_accessible_member(payload.member_id, db, user)]


def _prepare(
    payload: AskIn,
    db: Session,
    user: AppUser,
) -> tuple[list[Member], Conversation, str, str | None, str | None]:
    members = _scope_members(db, user, payload)
    primary = members[0]
    scope_key = "all" if payload.member_scope == "all" else primary.id

    if payload.conversation_id:
        conversation = dialog.load_conversation(db, payload.conversation_id, user.id, scope_key)
    else:
        conversation = dialog.start_conversation(
            db, user.household_id, user.id, scope_key, payload.question
        )
    resolved = dialog.resolve(db, conversation, payload.question)
    dialog.record(db, conversation, "user", payload.question)
    return members, conversation, scope_key, resolved.question, resolved.context_note


def _persist(
    db: Session,
    *,
    user: AppUser,
    conversation: Conversation,
    question: str,
    answer: Answer,
    scope_key: str,
    request: Request | None,
    transport: str,
) -> str:
    message = dialog.record(
        db,
        conversation,
        "assistant",
        answer.answer,
        intent=answer.intent,
        degraded=answer.degraded,
    )
    db.execute(
        delete(QaTrace).where(
            QaTrace.household_id == user.household_id,
            QaTrace.created_at < datetime.now(UTC) - timedelta(days=TRACE_RETENTION_DAYS),
        )
    )
    db.add(
        QaTrace(
            id=new_id("qatr"),
            household_id=user.household_id,
            user_id=user.id,
            member_scope=scope_key,
            question=question,
            intent=answer.intent,
            degraded=answer.degraded,
            latency_ms=answer.latency_ms,
            candidates=answer.trace.get("candidates", []),
            citations=[
                {
                    "handle": item.handle,
                    "kind": item.kind,
                    "document_id": item.document_id,
                    "page_no": item.page_no,
                }
                for item in answer.citations
            ],
        )
    )
    record(
        db,
        action="qa.ask",
        household_id=user.household_id,
        actor_id=user.id,
        target_type="conversation",
        target_id=conversation.id,
        detail={
            "conversation_id": conversation.id,
            "member_scope": scope_key,
            "intent": answer.intent,
            "risk": answer.risk,
            "transport": transport,
        },
        request=request,
    )
    db.commit()
    return message.id


def _ask_out(
    answer: Answer,
    *,
    conversation_id: str,
    context_note: str | None,
    scope: str,
) -> AskOut:
    return AskOut(
        intent=answer.intent,
        answer=answer.answer,
        citations=[
            CitationOut(
                handle=item.handle,
                kind=item.kind,
                document_id=item.document_id,
                page_no=item.page_no,
                bbox=item.bbox,
                title=item.title,
                snippet=item.snippet,
                unconfirmed=item.unconfirmed,
                member_name=item.member_name,
            )
            for item in answer.citations
        ],
        risk=answer.risk,
        note=answer.note,
        degraded=answer.degraded,
        latency_ms=answer.latency_ms,
        conversation_id=conversation_id,
        context_note=context_note,
        member_scope="all" if scope == "all" else "self",
        series=answer.series,
    )


@router.post("/ask", response_model=AskOut)
def ask_question(
    payload: AskIn,
    request: Request,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> AskOut:
    members, conversation, scope_key, resolved, context_note = _prepare(payload, db, user)
    answer = ask(
        db,
        members[0],
        resolved or payload.question,
        members=members,
        member_scope=payload.member_scope,
    )
    _persist(
        db,
        user=user,
        conversation=conversation,
        question=payload.question,
        answer=answer,
        scope_key=scope_key,
        request=request,
        transport="json",
    )
    return _ask_out(
        answer,
        conversation_id=conversation.id,
        context_note=context_note,
        scope=payload.member_scope,
    )


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


@router.post("/ask/stream")
def ask_stream(
    payload: AskIn,
    request: Request,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> StreamingResponse:
    members, conversation, scope_key, resolved, _context_note = _prepare(payload, db, user)
    conversation_id = conversation.id
    user_id = user.id
    question = resolved or payload.question
    original_question = payload.question
    member_scope = payload.member_scope

    def event_stream():
        from app.qa.graph import stream_ask

        session = get_session_factory()()
        try:
            conv = session.get(Conversation, conversation_id)
            actor = session.get(AppUser, user_id)
            if conv is None or actor is None:
                yield _sse("error", {"code": "not_found", "message": "对话不存在"})
                return
            final: Answer | None = None
            for event, data in stream_ask(
                session,
                members[0],
                question,
                members=members,
                member_scope=member_scope,
            ):
                if event == "result":
                    final = data
                    continue
                if event == "done":
                    continue
                yield _sse(event, data)
            if final is None:
                yield _sse("error", {"code": "empty_answer", "message": "没有生成回答"})
                return
            message_id = _persist(
                session,
                user=actor,
                conversation=conv,
                question=original_question,
                answer=final,
                scope_key=scope_key,
                request=None,
                transport="sse",
            )
            result = _ask_out(
                final,
                conversation_id=conversation_id,
                context_note=_context_note,
                scope=member_scope,
            )
            yield _sse(
                "done",
                {
                    "message_id": message_id,
                    "intent": final.intent,
                    "latency_ms": final.latency_ms,
                    "first_token_ms": final.first_token_ms,
                    "degraded": final.degraded,
                    "result": result.model_dump(mode="json"),
                },
            )
        except Exception:  # noqa: BLE001 — 流已开始，只能发 error 事件
            session.rollback()
            logger.exception("stream answer failed")
            yield _sse("error", {"code": "internal_error", "message": "回答生成失败，请重试"})
        finally:
            session.close()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
