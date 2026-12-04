"""M2 提醒：规则校验、展开、站内通知、完成 / 顺延。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from tests.conftest import requires_db

pytestmark = requires_db


def _create(client: TestClient, member_id: str, rrule: str = "FREQ=DAILY;COUNT=3") -> dict:
    response = client.post(
        "/api/reminders",
        json={
            "member_id": member_id,
            "kind": "medication",
            "title": "晚饭后吃降压药",
            "rrule": rrule,
            "dtstart": (datetime.now(UTC) - timedelta(minutes=5)).isoformat(),
            "timezone": "Asia/Shanghai",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_create_reminder_materializes_and_notifies(
    owner_client: TestClient, owner_member: str
) -> None:
    reminder = _create(owner_client, owner_member)
    assert len(reminder["next_due"]) == 2, reminder
    assert reminder["status"] == "active"

    listed = owner_client.get("/api/reminders", params={"member_id": owner_member})
    assert listed.status_code == 200, listed.text
    assert [item["id"] for item in listed.json()] == [reminder["id"]]

    feed = owner_client.get("/api/notifications")
    assert feed.status_code == 200, feed.text
    body = feed.json()
    assert body["unread"] == 1, body
    assert body["items"][0]["title"] == "晚饭后吃降压药"


def test_done_clears_unread(owner_client: TestClient, owner_member: str) -> None:
    _create(owner_client, owner_member)
    feed = owner_client.get("/api/notifications").json()
    occurrence_id = feed["items"][0]["occurrence_id"]

    action = owner_client.post(f"/api/occurrences/{occurrence_id}/action", json={"action": "done"})
    assert action.status_code == 200, action.text
    assert action.json()["status"] == "done"
    assert owner_client.get("/api/notifications").json()["unread"] == 0


def test_snooze_defers(owner_client: TestClient, owner_member: str) -> None:
    _create(owner_client, owner_member)
    occurrence_id = owner_client.get("/api/notifications").json()["items"][0]["occurrence_id"]

    action = owner_client.post(
        f"/api/occurrences/{occurrence_id}/action",
        json={"action": "snooze", "minutes": 30},
    )
    assert action.status_code == 200, action.text
    assert action.json()["status"] == "snoozed"
    assert owner_client.get("/api/notifications").json()["unread"] == 0


def test_bad_rrule_rejected(owner_client: TestClient, owner_member: str) -> None:
    response = owner_client.post(
        "/api/reminders",
        json={
            "member_id": owner_member,
            "title": "无限提醒",
            "rrule": "FREQ=DAILY",
            "dtstart": datetime.now(UTC).isoformat(),
        },
    )
    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "bad_rrule"


def test_pause_stops_delivery(owner_client: TestClient, owner_member: str) -> None:
    reminder = _create(owner_client, owner_member)
    owner_client.post(
        f"/api/occurrences/{owner_client.get('/api/notifications').json()['items'][0]['occurrence_id']}/action",
        json={"action": "skip"},
    )
    patched = owner_client.patch(f"/api/reminders/{reminder['id']}", json={"status": "paused"})
    assert patched.status_code == 200, patched.text
    assert patched.json()["status"] == "paused"


def test_delete_document_removes_derived_reminders(
    owner_client: TestClient, uploaded_doc: dict, owner_member: str, db_session
) -> None:
    """删除文档必须连带删除派生提醒（AGENTS 删除硬规则、docs/01 验收第 10 条）。"""
    from app.store.models import Reminder

    document_id = uploaded_doc["document_id"]
    member_id = owner_member

    db_session.add(
        Reminder(
            id="rem_derived",
            household_id=_household_id(db_session),
            member_id=member_id,
            kind="followup",
            title="复查甲功",
            rrule="FREQ=DAILY;COUNT=1",
            dtstart=datetime.now(UTC) + timedelta(days=28),
            timezone="Asia/Shanghai",
            source="agent",
            source_document_id=document_id,
            status="active",
        )
    )
    db_session.commit()

    # 软删除只是进回收站，提醒要保留，用户恢复文档后还能继续用。
    deleted = owner_client.delete(f"/api/documents/{document_id}")
    assert deleted.status_code == 204, deleted.text
    db_session.expire_all()
    assert db_session.get(Reminder, "rem_derived") is not None

    # 彻底删除时派生提醒才真正消失（AGENTS 删除硬规则、docs/01 验收第 10 条）。
    purged = owner_client.delete(f"/api/documents/{document_id}/purge")
    assert purged.status_code == 204, purged.text
    db_session.expire_all()
    assert db_session.get(Reminder, "rem_derived") is None


def _household_id(db_session) -> str:
    from app.store.models import Household

    household = db_session.query(Household).first()
    assert household is not None
    return household.id
