"""多轮指代：问题里没有指标名、但带了「他 / 这个 / 那项」时，回看上一轮的指标。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.ids import new_id
from app.ingest.analyte import AnalyteDict
from app.store.models import Conversation, Message

PRONOUN_RE = re.compile(
    r"他|她|它|这个|那个|该|这项|那项|这指标|那指标|上面|刚才|之前提|同样的|还有呢|呢\?|呢？"
)
CONTEXT_WINDOW = 6


@dataclass
class Resolution:
    question: str
    context_note: str | None = None


def load_conversation(
    db: Session, conversation_id: str, user_id: str, member_id: str
) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if (
        conversation is None
        or conversation.user_id != user_id
        or conversation.member_scope != member_id
    ):
        from app.core.errors import AppError

        raise AppError("not_found", "对话不存在", status_code=404)
    return conversation


def start_conversation(
    db: Session, household_id: str, user_id: str, member_id: str, title: str
) -> Conversation:
    conversation = Conversation(
        id=new_id("conv"),
        household_id=household_id,
        user_id=user_id,
        member_scope=member_id,
        title=title.strip()[:60] or "新对话",
        last_active=datetime.now(UTC),
    )
    db.add(conversation)
    db.commit()
    return conversation


def _previous_user_messages(db: Session, conversation_id: str) -> list[str]:
    rows = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id, Message.role == "user")
            .order_by(Message.created_at.desc())
            .limit(CONTEXT_WINDOW)
        )
    )
    return [row.content_md for row in rows]


def resolve(db: Session, conversation: Conversation, question: str) -> Resolution:
    """仅在原问题没有指标名、且含指代词时改写；改写结果会在回答里注明来源轮次。"""
    dictionary = AnalyteDict.load(db)
    if dictionary.find_question_analytes(question):
        return Resolution(question=question)

    if not PRONOUN_RE.search(question):
        return Resolution(question=question)

    for previous in _previous_user_messages(db, conversation.id):
        analytes = dictionary.find_question_analytes(previous)
        if analytes:
            name = analytes[0].name_cn
            return Resolution(
                question=f"{name} {question}",
                context_note=f"按上一轮提到的「{name}」理解",
            )
    return Resolution(question=question)


def record(db: Session, conversation: Conversation, role: str, content: str, **extra) -> Message:
    message = Message(
        id=new_id("msg"),
        conversation_id=conversation.id,
        role=role,
        content_md=content,
        **extra,
    )
    db.add(message)
    conversation.last_active = datetime.now(UTC)
    db.commit()
    return message
