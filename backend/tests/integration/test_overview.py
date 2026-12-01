"""M2 健康概览：最新指标、趋势点、就诊时间线。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import requires_db

pytestmark = requires_db


def test_overview_lists_latest_and_timeline(
    owner_client: TestClient, owner_member: str, uploaded_doc: dict
) -> None:
    response = owner_client.get(f"/api/members/{owner_member}/overview")
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["name"] == "王建国"
    assert {item["analyte_name"] for item in body["latest"]} == {
        "肌酐",
        "总胆固醇",
        "空腹血糖",
    }
    assert body["document_count"] == 1
    assert body["pending_count"] == 3
    assert body["timeline"][0]["document_id"] == uploaded_doc["document_id"]


def test_overview_empty_member(owner_client: TestClient) -> None:
    created = owner_client.post(
        "/api/members", json={"name": "王小雨", "relation": "女儿", "sex": "female"}
    )
    member_id = created.json()["id"]
    body = owner_client.get(f"/api/members/{member_id}/overview").json()
    assert body["latest"] == []
    assert body["timeline"] == []
    assert body["document_count"] == 0
