"""提醒规则展开与站内投递。M2 没有常驻 worker，改由读写接口触发 sweep。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from dateutil.rrule import rrulestr
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.ids import new_id
from app.store.models import Delivery, Occurrence, Reminder

HORIZON_DAYS = 60
PAST_DAYS = 1
MISSED_AFTER = timedelta(hours=6)
MAX_MATERIALIZE = 400

ALLOWED_FREQ = {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"}


class RRuleError(ValueError):
    """RRULE 不合法，直接 400。"""


def validate_rrule(text: str, dtstart: datetime) -> None:
    parts = [item.strip() for item in text.strip().split(";") if item.strip()]
    if not parts:
        raise RRuleError("重复规则不能为空")
    values: dict[str, str] = {}
    for part in parts:
        if "=" not in part:
            raise RRuleError(f"无法识别的规则片段：{part}")
        key, value = part.split("=", 1)
        values[key.strip().upper()] = value.strip().upper()

    freq = values.get("FREQ")
    if freq not in ALLOWED_FREQ:
        raise RRuleError("只支持按天 / 周 / 月 / 年重复")
    if "COUNT" not in values and "UNTIL" not in values:
        raise RRuleError("重复规则必须带 COUNT 或 UNTIL，避免无限展开")
    try:
        interval = int(values.get("INTERVAL", "1"))
    except ValueError as exc:
        raise RRuleError("INTERVAL 必须是整数") from exc
    if not 1 <= interval <= 365:
        raise RRuleError("INTERVAL 超出 1–365")
    if "COUNT" in values:
        try:
            count = int(values["COUNT"])
        except ValueError as exc:
            raise RRuleError("COUNT 必须是整数") from exc
        if not 1 <= count <= 1000:
            raise RRuleError("COUNT 超出 1–1000")

    try:
        rule = rrulestr(text, dtstart=dtstart)
        first_day = rule.after(dtstart - timedelta(seconds=1), inc=True)
    except Exception as exc:  # noqa: BLE001
        raise RRuleError("重复规则无法解析") from exc
    if first_day is None:
        raise RRuleError("重复规则没有可用的触发时间")
    same_day = [
        item
        for item in rule.between(
            first_day.replace(hour=0, minute=0, second=0),
            first_day.replace(hour=23, minute=59, second=59),
            inc=True,
        )
    ]
    if len(same_day) > 4:
        raise RRuleError("同一天最多 4 次提醒")


def _rule(reminder: Reminder):
    return rrulestr(reminder.rrule, dtstart=reminder.dtstart)


def materialize(db: Session, reminder: Reminder, now: datetime | None = None) -> int:
    """把 [now-1d, now+60d] 的触发点补成 occurrence，幂等。"""
    current = now or datetime.now(UTC)
    start = current - timedelta(days=PAST_DAYS)
    end = current + timedelta(days=HORIZON_DAYS)
    existing = set(
        db.scalars(
            select(Occurrence.due_at).where(
                Occurrence.reminder_id == reminder.id,
                Occurrence.due_at >= start,
                Occurrence.due_at <= end,
            )
        )
    )

    created = 0
    rule = _rule(reminder)
    for trigger in rule.between(start, end, inc=True):
        if trigger in existing:
            continue
        db.add(
            Occurrence(
                id=new_id("occ"),
                reminder_id=reminder.id,
                due_at=trigger,
                status="pending",
            )
        )
        created += 1
        if created >= MAX_MATERIALIZE:
            break
    if created:
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            created = 0
    return created


def next_due(reminder: Reminder, count: int = 3, now: datetime | None = None) -> list[datetime]:
    current = now or datetime.now(UTC)
    rule = _rule(reminder)
    return [item for item in rule.xafter(current, count=count, inc=True)]


def sweep(db: Session, household_id: str, now: datetime | None = None) -> None:
    """展开活跃规则，并把到期 pending 认领成 sent + 站内投递。"""
    current = now or datetime.now(UTC)

    reminders = list(
        db.scalars(
            select(Reminder).where(
                Reminder.household_id == household_id, Reminder.status == "active"
            )
        )
    )
    for reminder in reminders:
        materialize(db, reminder, current)

    # 顺延到点 -> pending
    snoozed = list(
        db.scalars(
            select(Occurrence)
            .join(Reminder, Reminder.id == Occurrence.reminder_id)
            .where(
                Reminder.household_id == household_id,
                Occurrence.status == "snoozed",
                Occurrence.snooze_until.is_not(None),
                Occurrence.snooze_until <= current,
            )
        )
    )
    for item in snoozed:
        item.status = "pending"
        item.snooze_until = None
    if snoozed:
        db.commit()

    # 超过 6 小时未处理 -> missed
    stale = list(
        db.scalars(
            select(Occurrence)
            .join(Reminder, Reminder.id == Occurrence.reminder_id)
            .where(
                Reminder.household_id == household_id,
                Occurrence.status == "pending",
                Occurrence.due_at < current - MISSED_AFTER,
            )
        )
    )
    for item in stale:
        item.status = "missed"
    if stale:
        db.commit()

    due = list(
        db.scalars(
            select(Occurrence)
            .join(Reminder, Reminder.id == Occurrence.reminder_id)
            .where(
                Reminder.household_id == household_id,
                Reminder.status == "active",
                Occurrence.status == "pending",
                Occurrence.due_at <= current,
            )
            .order_by(Occurrence.due_at)
            .limit(50)
        )
    )
    if not due:
        return

    for item in due:
        item.status = "sent"
        db.add(
            Delivery(
                id=new_id("dlv"),
                occurrence_id=item.id,
                reminder_id=item.reminder_id,
                channel="inapp",
            )
        )
    db.flush()
    db.commit()
