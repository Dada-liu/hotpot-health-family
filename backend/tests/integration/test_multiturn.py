"""M2 多轮：同一会话里的指代改写，以及跨成员复用会话的拒绝。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import requires_db

pytestmark = requires_db


def test_pronoun_followup_reuses_analyte(
    owner_client: TestClient, owner_member: str, uploaded_doc: dict
) -> None:
    first = owner_client.post(
        "/api/qa/ask", json={"member_id": owner_member, "question": "肌酐是多少？"}
    ).json()
    assert first["conversation_id"]

    second = owner_client.post(
        "/api/qa/ask",
        json={
            "member_id": owner_member,
            "question": "那它的参考范围呢？",
            "conversation_id": first["conversation_id"],
        },
    )
    assert second.status_code == 200, second.text
    body = second.json()
    assert body["intent"] == "structured"
    assert body["context_note"] and "肌酐" in body["context_note"]
    assert "参考" in body["answer"]
    assert body["conversation_id"] == first["conversation_id"]


def test_followup_without_pronoun_keeps_question(
    owner_client: TestClient, owner_member: str, uploaded_doc: dict
) -> None:
    first = owner_client.post(
        "/api/qa/ask", json={"member_id": owner_member, "question": "肌酐是多少？"}
    ).json()
    body = owner_client.post(
        "/api/qa/ask",
        json={
            "member_id": owner_member,
            "question": "饮食上要注意什么？",
            "conversation_id": first["conversation_id"],
        },
    ).json()
    assert body["context_note"] is None
    assert body["intent"] == "narrative"


def test_conversation_bound_to_member(
    owner_client: TestClient, owner_member: str, uploaded_doc: dict
) -> None:
    first = owner_client.post(
        "/api/qa/ask", json={"member_id": owner_member, "question": "肌酐是多少？"}
    ).json()
    other = owner_client.post(
        "/api/members", json={"name": "王小雨", "relation": "女儿", "sex": "female"}
    ).json()

    response = owner_client.post(
        "/api/qa/ask",
        json={
            "member_id": other["id"],
            "question": "那它的参考范围呢？",
            "conversation_id": first["conversation_id"],
        },
    )
    assert response.status_code == 404, response.text
