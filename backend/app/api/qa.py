"""问答接口。一次性返回 JSON；M2 起支持 conversation_id 做多轮指代。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import current_user, get_accessible_member
from app.api.schemas import AskIn, AskOut, CitationOut
from app.core.audit import record
from app.core.db import get_session
from app.qa import dialog
from app.qa.service import ask
from app.store.models import AppUser

router = APIRouter(prefix="/qa", tags=["qa"])


@router.post("/ask", response_model=AskOut)
def ask_question(
    payload: AskIn,
    request: Request,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> AskOut:
    member = get_accessible_member(payload.member_id, db, user)

    if payload.conversation_id:
        conversation = dialog.load_conversation(db, payload.conversation_id, user.id, member.id)
    else:
        conversation = dialog.start_conversation(
            db, user.household_id, user.id, member.id, payload.question
        )

    resolved = dialog.resolve(db, conversation, payload.question)
    answer = ask(db, member, resolved.question)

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
    record(
        db,
        action="qa.ask",
        household_id=user.household_id,
        actor_id=user.id,
        target_type="conversation",
        target_id=conversation.id,
        detail={
            "conversation_id": conversation.id,
            "member_scope": member.id,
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
            )
            for item in answer.citations
        ],
        risk=answer.risk,
        note=answer.note,
        degraded=answer.degraded,
        latency_ms=answer.latency_ms,
        conversation_id=conversation.id,
        context_note=resolved.context_note,
    )
