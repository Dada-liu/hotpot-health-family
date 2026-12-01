"""问答接口。M1.1 一次性返回 JSON；SSE 流式见 docs/06 第 4.3 节，M2 接入。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import current_user, get_accessible_member
from app.api.schemas import AskIn, AskOut, CitationOut
from app.core.db import get_session
from app.qa.service import ask
from app.store.models import AppUser

router = APIRouter(prefix="/qa", tags=["qa"])


@router.post("/ask", response_model=AskOut)
def ask_question(
    payload: AskIn,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> AskOut:
    member = get_accessible_member(payload.member_id, db, user)
    answer = ask(db, member, payload.question)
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
            )
            for item in answer.citations
        ],
        risk=answer.risk,
        note=answer.note,
        degraded=answer.degraded,
        latency_ms=answer.latency_ms,
    )
