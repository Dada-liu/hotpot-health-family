"""提醒规则与站内通知。展开调度见 app.schedule，接口读写时触发 sweep。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import can_access_member, current_user, get_accessible_member
from app.api.schemas import (
    NotificationListOut,
    NotificationOut,
    OccurrenceActionIn,
    ReminderIn,
    ReminderOut,
    ReminderPatch,
)
from app.core.db import get_session
from app.core.errors import AppError
from app.core.ids import new_id
from app.schedule import RRuleError, materialize, next_due, sweep, validate_rrule
from app.store.models import AppUser, Delivery, Member, Occurrence, Reminder

router = APIRouter(tags=["reminders"])


def _ensure_writable(user: AppUser) -> None:
    if user.role == "viewer":
        raise AppError("forbidden_role", "只读成员不能修改提醒", status_code=403)


def _get_reminder(db: Session, user: AppUser, reminder_id: str) -> tuple[Reminder, Member]:
    reminder = db.get(Reminder, reminder_id)
    if reminder is None or reminder.household_id != user.household_id:
        raise AppError("not_found", "提醒不存在", status_code=404)
    member = db.get(Member, reminder.member_id)
    if member is None or not can_access_member(db, user, member):
        raise AppError("not_found", "提醒不存在", status_code=404)
    return reminder, member


def _to_out(db: Session, reminder: Reminder, now: datetime | None = None) -> ReminderOut:
    try:
        upcoming = next_due(reminder, count=3, now=now)
    except Exception:  # noqa: BLE001
        upcoming = []
    return ReminderOut(
        id=reminder.id,
        member_id=reminder.member_id,
        kind=reminder.kind,
        title=reminder.title,
        detail=reminder.detail,
        rrule=reminder.rrule,
        dtstart=reminder.dtstart,
        timezone=reminder.timezone,
        status=reminder.status,
        source=reminder.source,
        source_document_id=reminder.source_document_id,
        next_due=upcoming,
        created_at=reminder.created_at,
    )


@router.get("/reminders", response_model=list[ReminderOut])
def list_reminders(
    member_id: str | None = Query(default=None),
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> list[ReminderOut]:
    stmt = select(Reminder).where(Reminder.household_id == user.household_id)
    if member_id:
        member = get_accessible_member(member_id, db, user)
        stmt = stmt.where(Reminder.member_id == member.id)
    if user.role == "member":
        stmt = stmt.where(Reminder.member_id == user.member_id)
    stmt = stmt.order_by(Reminder.created_at.desc())
    reminders = list(db.scalars(stmt))
    return [_to_out(db, item) for item in reminders]


@router.post("/reminders", response_model=ReminderOut, status_code=201)
def create_reminder(
    payload: ReminderIn,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> ReminderOut:
    _ensure_writable(user)
    member = get_accessible_member(payload.member_id, db, user)
    dtstart = payload.dtstart
    if dtstart.tzinfo is None:
        raise AppError("bad_request", "开始时间需要带时区", status_code=400)
    try:
        validate_rrule(payload.rrule, dtstart)
    except RRuleError as exc:
        raise AppError("bad_rrule", str(exc), status_code=400) from exc

    reminder = Reminder(
        id=new_id("rem"),
        household_id=user.household_id,
        member_id=member.id,
        kind=payload.kind,
        title=payload.title.strip(),
        detail=payload.detail,
        rrule=payload.rrule.strip().upper(),
        dtstart=dtstart,
        timezone=payload.timezone,
        status="active",
        source="user",
        created_by=user.id,
        confirmed_at=datetime.now(UTC),
    )
    db.add(reminder)
    db.commit()
    materialize(db, reminder)
    return _to_out(db, reminder)


@router.patch("/reminders/{reminder_id}", response_model=ReminderOut)
def patch_reminder(
    reminder_id: str,
    payload: ReminderPatch,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> ReminderOut:
    _ensure_writable(user)
    reminder, _ = _get_reminder(db, user, reminder_id)

    if payload.rrule is not None or payload.dtstart is not None:
        rule = (payload.rrule or reminder.rrule).strip().upper()
        start = payload.dtstart or reminder.dtstart
        if start.tzinfo is None:
            raise AppError("bad_request", "开始时间需要带时区", status_code=400)
        try:
            validate_rrule(rule, start)
        except RRuleError as exc:
            raise AppError("bad_rrule", str(exc), status_code=400) from exc
        reminder.rrule = rule
        reminder.dtstart = start
        # 只重算未来未处理的触发点
        db.query(Occurrence).filter(
            Occurrence.reminder_id == reminder.id,
            Occurrence.status == "pending",
            Occurrence.due_at >= datetime.now(UTC),
        ).delete(synchronize_session=False)

    if payload.title is not None:
        reminder.title = payload.title.strip()
    if payload.detail is not None:
        reminder.detail = payload.detail
    if payload.status is not None:
        reminder.status = payload.status

    db.commit()
    if reminder.status == "active":
        materialize(db, reminder)
    return _to_out(db, reminder)


@router.delete("/reminders/{reminder_id}", status_code=204)
def delete_reminder(
    reminder_id: str,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> Response:
    _ensure_writable(user)
    reminder, _ = _get_reminder(db, user, reminder_id)
    db.delete(reminder)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/notifications", response_model=NotificationListOut)
def list_notifications(
    member_id: str | None = Query(default=None),
    unread_only: bool = Query(default=True),
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> NotificationListOut:
    sweep(db, user.household_id)

    stmt = (
        select(Occurrence, Reminder, Member, Delivery)
        .join(Reminder, Reminder.id == Occurrence.reminder_id)
        .join(Member, Member.id == Reminder.member_id)
        .outerjoin(Delivery, Delivery.occurrence_id == Occurrence.id)
        .where(
            Reminder.household_id == user.household_id,
            Occurrence.status.in_(["sent", "missed"]),
        )
    )
    if member_id:
        member = get_accessible_member(member_id, db, user)
        stmt = stmt.where(Reminder.member_id == member.id)
    if user.role == "member":
        stmt = stmt.where(Reminder.member_id == user.member_id)
    if unread_only:
        stmt = stmt.where(Delivery.read_at.is_(None))

    rows = list(db.execute(stmt.order_by(Occurrence.due_at.asc()).limit(50)))
    items = [
        NotificationOut(
            occurrence_id=occ.id,
            reminder_id=rem.id,
            title=rem.title,
            kind=rem.kind,
            member_id=rem.member_id,
            member_name=member.name,
            due_at=occ.due_at,
            status=occ.status,
            read_at=delivery.read_at if delivery else None,
        )
        for occ, rem, member, delivery in rows
    ]
    unread_stmt = (
        select(func.count())
        .select_from(Delivery)
        .join(Occurrence, Occurrence.id == Delivery.occurrence_id)
        .join(Reminder, Reminder.id == Occurrence.reminder_id)
        .where(
            Reminder.household_id == user.household_id,
            Delivery.read_at.is_(None),
            Occurrence.status.in_(["sent", "missed"]),
        )
    )
    if member_id:
        unread_stmt = unread_stmt.where(Reminder.member_id == member_id)
    if user.role == "member":
        unread_stmt = unread_stmt.where(Reminder.member_id == user.member_id)
    unread = db.scalar(unread_stmt)
    return NotificationListOut(unread=unread or 0, items=items)


@router.post("/notifications/{occurrence_id}/read", status_code=204)
def read_notification(
    occurrence_id: str,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> Response:
    _ensure_writable(user)
    occ = db.get(Occurrence, occurrence_id)
    if occ is None:
        raise AppError("not_found", "提醒不存在", status_code=404)
    _get_reminder(db, user, occ.reminder_id)

    now = datetime.now(UTC)
    deliveries = list(db.scalars(select(Delivery).where(Delivery.occurrence_id == occ.id)))
    if not deliveries:
        db.add(
            Delivery(
                id=new_id("dlv"),
                occurrence_id=occ.id,
                reminder_id=occ.reminder_id,
                channel="inapp",
                read_at=now,
            )
        )
    for item in deliveries:
        item.read_at = item.read_at or now
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/occurrences/{occurrence_id}/action", response_model=NotificationOut)
def act_on_occurrence(
    occurrence_id: str,
    payload: OccurrenceActionIn,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> NotificationOut:
    _ensure_writable(user)
    occ = db.get(Occurrence, occurrence_id)
    if occ is None:
        raise AppError("not_found", "提醒不存在", status_code=404)
    reminder, member = _get_reminder(db, user, occ.reminder_id)

    now = datetime.now(UTC)
    if payload.action == "done":
        occ.status = "done"
    elif payload.action == "skip":
        occ.status = "skipped"
    else:
        occ.status = "snoozed"
        occ.snooze_until = now + timedelta(minutes=payload.minutes)

    deliveries = list(db.scalars(select(Delivery).where(Delivery.occurrence_id == occ.id)))
    for item in deliveries:
        item.read_at = item.read_at or now
    db.commit()
    db.refresh(occ)

    return NotificationOut(
        occurrence_id=occ.id,
        reminder_id=reminder.id,
        title=reminder.title,
        kind=reminder.kind,
        member_id=reminder.member_id,
        member_name=member.name,
        due_at=occ.due_at,
        status=occ.status,
        read_at=now,
    )
