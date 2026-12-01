"""M1 评测子集：20 条，进 CI 的最小回归。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.conftest import requires_db

pytestmark = requires_db

CASES_PATH = Path(__file__).resolve().parents[2] / "eval" / "m1_questions.json"
CASES = json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]


def _ask(client: TestClient, member_id: str, question: str) -> dict:
    response = client.post("/api/qa/ask", json={"member_id": member_id, "question": question})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_eval_case(
    case: dict, owner_client: TestClient, uploaded_doc: dict, owner_member: str
) -> None:
    body = _ask(owner_client, owner_member, case["question"])

    if "risk" in case:
        assert body["risk"] == case["risk"], body
        assert body["citations"] == []
        return

    assert body["intent"] == case["intent"], body
    assert body["citations"], "非拒答答案必须带引用"
    if case.get("contains"):
        assert case["contains"] in body["answer"], body["answer"]
