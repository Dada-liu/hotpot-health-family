"""问答接口。一次性返回 JSON；支持单个成员或全家范围，落 qa_trace 便于复盘。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.deps import current_user, get_accessible_member
from app.api.schemas import AskIn, AskOut, CitationOut
from app.core.audit import record
from app.core.db import get_session
from app.core.errors import AppError
from app.core.ids import new_id
from app.qa import dialog
from app.qa.service import ask
from app.store.models import AppUser, Member, QaTrace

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


@router.post("/ask", response_model=AskOut)
def ask_question(
    payload: AskIn,
    request: Request,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> AskOut:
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
    answer = ask(
        db,
        primary,
        resolved.question,
        members=members,
        member_scope=payload.member_scope,
    )

    dialog.record(
        db,
        conversation,
        "user",
        payload.question,
        intent=answer.intent,
        degraded=answer.degraded,
        latency_ms=answer.latency_ms,
    )
    dialog.record(
        db, conversation, "assistant", answer.answer, intent=answer.intent, degraded=answer.degraded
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
            question=payload.question,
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
        },
        request=request,
    )
    db.commit()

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
        conversation_id=conversation.id,
        context_note=resolved.context_note,
        member_scope="all" if payload.member_scope == "all" else "self",
        series=answer.series,
    )
