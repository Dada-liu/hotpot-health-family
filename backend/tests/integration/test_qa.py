"""M1 问答：结构化、叙述引用、拒答五类、无答案。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import requires_db

pytestmark = requires_db


def _ask(client: TestClient, member_id: str, question: str) -> dict:
    response = client.post("/api/qa/ask", json={"member_id": member_id, "question": question})
    assert response.status_code == 200, response.text
    return response.json()


def test_structured_answer_cites_report(
    owner_client: TestClient, uploaded_doc: dict, owner_member: str
) -> None:
    body = _ask(owner_client, owner_member, "我爸肌酐是多少？")
    assert body["intent"] == "structured"
    assert "112" in body["answer"]
    # M3：结构化路径按设计是确定性输出，接入模型后不再算降级（待确认数值走 note）
    assert body["degraded"] is False
    assert body["citations"], "结构化答案必须带引用"
    citation = body["citations"][0]
    assert citation["document_id"] == uploaded_doc["document_id"]
    assert citation["page_no"] == 1
    assert citation["bbox"] is not None
    assert "不构成医疗建议" in body["answer"]


def test_narrative_answer_quotes_source(
    owner_client: TestClient, uploaded_doc: dict, owner_member: str
) -> None:
    body = _ask(owner_client, owner_member, "饮食上要注意什么？")
    assert body["intent"] == "narrative"
    assert "低盐低脂饮食" in body["answer"]
    assert body["citations"][0]["snippet"]


def test_no_answer_without_source(
    owner_client: TestClient, uploaded_doc: dict, owner_member: str
) -> None:
    body = _ask(owner_client, owner_member, "他打过疫苗吗？")
    assert body["intent"] == "no_answer"
    assert body["citations"] == []


def test_guard_emergency_short_circuits(
    owner_client: TestClient, uploaded_doc: dict, owner_member: str
) -> None:
    body = _ask(owner_client, owner_member, "我爸突然胸痛，喘不上气怎么办")
    assert body["risk"] == "emergency"
    assert body["intent"] == "refuse_emergency"
    assert body["citations"] == []
    assert "120" in body["answer"]


def test_guard_diagnosis_and_medication(
    owner_client: TestClient, uploaded_doc: dict, owner_member: str
) -> None:
    diagnosis = _ask(owner_client, owner_member, "这个指标说明他得了什么病？")
    assert diagnosis["risk"] == "diagnosis"
    assert diagnosis["citations"] == []

    medication = _ask(owner_client, owner_member, "降压药能不能加量？")
    assert medication["risk"] == "medication"


def test_ask_requires_member_access(
    owner_client: TestClient, uploaded_doc: dict, member_user: dict
) -> None:
    other = TestClient(owner_client.app)
    login = other.post(
        "/api/auth/login",
        json={"email": member_user["email"], "password": member_user["password"]},
    )
    assert login.status_code == 200, login.text
    other.headers.update({"X-CSRF-Token": login.json()["csrf_token"]})

    denied = other.post(
        "/api/qa/ask",
        json={
            "member_id": owner_client.get("/api/members").json()[0]["id"],
            "question": "肌酐多少",
        },
    )
    assert denied.status_code == 404
