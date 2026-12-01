"""M3 向量链路集成测试：入库写 dense/model_rev、dense 召回、降级回字面。

需要真实 PostgreSQL 与 Ollama；任一不可用时跳过（不用 mock 顶替模型）。
"""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.ollama import OllamaClient, get_client, reset_client
from app.retrieve.search import dense_hits, hybrid_hits
from app.store.models import Chunk, Document
from tests.conftest import requires_db

pytestmark = requires_db


def _ollama_up() -> bool:
    try:
        response = httpx.get(f"{get_settings().ollama_url}/api/tags", timeout=2.0)
        return response.status_code == 200
    except Exception:  # noqa: BLE001
        return False


requires_ollama = pytest.mark.skipif(not _ollama_up(), reason="需要本机 Ollama")


@pytest.fixture(autouse=True)
def _fresh_model_client():
    reset_client()
    yield
    reset_client()


def _household_of(db: Session, document_id: str) -> tuple[str, str]:
    document = db.get(Document, document_id)
    assert document is not None
    return document.household_id, document.member_id


@requires_ollama
def test_ingest_writes_dense_and_model_rev(
    owner_client: TestClient, uploaded_doc: dict, db_session: Session
) -> None:
    chunks = (
        db_session.query(Chunk).filter(Chunk.document_id == uploaded_doc["document_id"]).all()
    )
    assert chunks, "上传后应生成 chunk"
    assert all(chunk.dense is not None and len(chunk.dense) == 1024 for chunk in chunks)
    rev = get_settings().embed_model
    assert all(chunk.model_rev == rev for chunk in chunks)


@requires_ollama
def test_dense_hits_recall_paraphrase(
    owner_client: TestClient, uploaded_doc: dict, db_session: Session
) -> None:
    household_id, member_id = _household_of(db_session, uploaded_doc["document_id"])
    hits = dense_hits(db_session, household_id, member_id, "血脂高不高", get_client())
    assert hits, "改写问法应能被 dense 召回"
    assert hits[0].score >= 0.4, f"top1 分数异常: {hits[0].score}"
    assert all(hits[i].score >= hits[i + 1].score for i in range(len(hits) - 1))


@requires_ollama
def test_dense_only_candidates_do_not_gate_answer(
    owner_client: TestClient, uploaded_doc: dict, db_session: Session, owner_member: str
) -> None:
    """语义相近但档案里没有的内容（尿酸）不能仅靠 dense 命中就构成"找到"。

    门控口径（docs/05 第 4.3 节）：dense 独有候选保留在融合列表里交重排门控，
    min_rerank_score 全灭时回答 no_answer；重排不可用时由字面命中兜底门控。
    """
    household_id, member_id = _household_of(db_session, uploaded_doc["document_id"])
    result = hybrid_hits(db_session, household_id, member_id, "尿酸是多少")
    assert result.used_dense is True
    lexical_ids = {hit.chunk.id for hit in result.lexical}
    assert any(hit.chunk.id not in lexical_ids for hit in result.hits), (
        "dense 独有候选应保留在融合列表中供重排打分"
    )

    response = owner_client.post(
        "/api/qa/ask", json={"member_id": owner_member, "question": "尿酸是多少"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["intent"] == "no_answer", body
    assert body["citations"] == []


def test_embedding_down_falls_back_to_lexical(
    owner_client: TestClient, uploaded_doc: dict, db_session: Session
) -> None:
    household_id, member_id = _household_of(db_session, uploaded_doc["document_id"])
    dead = OllamaClient(
        base_url="http://127.0.0.1:9",
        embed_model="unreachable",
        llm_model="unreachable",
        embed_timeout=1.0,
    )
    result = hybrid_hits(
        db_session, household_id, member_id, "肌酐是多少", embedder=dead, limit=20
    )
    assert result.used_dense is False
    assert result.degradations == ["embedding"]
    assert result.hits, "字面召回必须仍然可用"
