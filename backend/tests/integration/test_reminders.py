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
