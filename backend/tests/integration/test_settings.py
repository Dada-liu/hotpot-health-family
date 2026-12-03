"""M4 设置 API 集成测试：权限矩阵、保存/乐观锁、连接测试、重建索引、配置生效。

需要真实 PostgreSQL；涉及真实模型调用的用例在 Ollama 不可用时跳过（不用 mock 顶替）。
"""

from __future__ import annotations

import time

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.ollama import get_client_for
from app.models.rerank import get_reranker_for
from app.retrieve.search import hybrid_hits
from app.settings.service import load_config
from app.store.models import AppUser, Chunk, Document, Household
from tests.conftest import requires_db

pytestmark = requires_db


def _ollama_up() -> bool:
    try:
        response = httpx.get(f"{get_settings().ollama_url}/api/tags", timeout=2.0)
        return response.status_code == 200
    except Exception:  # noqa: BLE001
        return False


requires_ollama = pytest.mark.skipif(not _ollama_up(), reason="需要本机 Ollama")


def _current_config(client: TestClient) -> dict:
    response = client.get("/api/settings/models")
    assert response.status_code == 200, response.text
    return response.json()


def _put(client: TestClient, config: dict, revision: int) -> httpx.Response:
    return client.put("/api/settings/models", json={"revision": revision, "config": config})


def _login(client: TestClient, email: str, password: str) -> TestClient:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    token = client.cookies.get("fhk_csrf")
    if token:
        client.headers.update({"X-CSRF-Token": token})
    return client


@pytest.fixture
def viewer_user(db_session: Session, owner_client: TestClient) -> dict[str, str]:
    household = db_session.query(Household).first()
    assert household is not None
    user = AppUser(
        id="usr_test_viewer",
        household_id=household.id,
        email="viewer@example.com",
        password_hash=hash_password("viewer2026ok"),
        role="viewer",
    )
    db_session.add(user)
    db_session.commit()
    return {"email": user.email, "password": "viewer2026ok"}


# ---------- 权限矩阵 ----------


def test_get_models_returns_defaults(owner_client: TestClient) -> None:
    body = _current_config(owner_client)
    assert body["revision"] == 0
    assert body["allow_external"] is False
    assert body["config"]["embed"]["dim"] == 1024
    assert body["config"]["llm"]["temperature"] == 0.2
    assert body["sources"]["llm.model"] == "default"
    assert set(body["health"]) == {"embed", "rerank", "llm", "ocr"}
    assert body["reindex"]["state"] in {"idle", "done", "failed", "running"}
    assert body["embed_stale_chunks"] >= 0


def test_settings_require_auth(client: TestClient) -> None:
    assert client.get("/api/settings/models").status_code == 401
    # 写请求先过 CSRF 双提交校验：配上成对令牌后应落在认证层 401
    client.cookies.set("fhk_csrf", "test-token")
    client.headers.update({"X-CSRF-Token": "test-token"})
    assert client.put("/api/settings/models", json={}).status_code == 401
    assert client.post("/api/settings/models/test", json={}).status_code == 401
    assert client.post("/api/settings/models/reindex").status_code == 401


def test_settings_forbidden_for_member_and_viewer(
    client: TestClient, owner_client: TestClient, member_user: dict, viewer_user: dict
) -> None:
    for account in (member_user, viewer_user):
        session = _login(client, account["email"], account["password"])
        assert session.get("/api/settings/models").status_code == 403
        assert (
            session.put(
                "/api/settings/models", json={"revision": 0, "config": {}}
            ).status_code
            == 403
        )
        assert session.post("/api/settings/models/test", json={}).status_code == 403
        assert session.post("/api/settings/models/reindex").status_code == 403


# ---------- 保存、来源、乐观锁 ----------


def test_put_saves_and_marks_db_source(owner_client: TestClient) -> None:
    body = _current_config(owner_client)
    config = body["config"]
    config["llm"]["temperature"] = 0.7
    config["rerank"]["top_n"] = 3

    response = _put(owner_client, config, body["revision"])
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved["revision"] == body["revision"] + 1
    assert saved["config"]["llm"]["temperature"] == 0.7
    assert saved["sources"]["llm.temperature"] == "db"
    assert saved["sources"]["rerank.top_n"] == "db"
    assert saved["sources"]["llm.model"] == "default"
    assert saved["updated_by"] is not None

    again = _current_config(owner_client)
    assert again["revision"] == saved["revision"]
    assert again["config"]["rerank"]["top_n"] == 3


def test_put_same_config_does_not_bump(owner_client: TestClient) -> None:
    body = _current_config(owner_client)
    first = _put(owner_client, body["config"], body["revision"])
    assert first.status_code == 200
    revision = first.json()["revision"]

    second = _put(owner_client, first.json()["config"], revision)
    assert second.status_code == 200
    assert second.json()["revision"] == revision


def test_put_revision_conflict(owner_client: TestClient) -> None:
    body = _current_config(owner_client)
    config = body["config"]
    config["llm"]["temperature"] = 0.5
    assert _put(owner_client, config, body["revision"]).status_code == 200

    stale = _put(owner_client, config, body["revision"])  # 旧 revision 再提交
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "revision_conflict"


def test_put_invalid_field(owner_client: TestClient) -> None:
    body = _current_config(owner_client)
    config = body["config"]
    config["llm"]["temperature"] = 2.0
    response = _put(owner_client, config, body["revision"])
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_argument"

    config = body["config"]
    config["embed"]["dim"] = 768
    assert _put(owner_client, config, body["revision"]).status_code == 400


def test_external_url_rejected_without_flag(owner_client: TestClient) -> None:
    body = _current_config(owner_client)
    config = body["config"]
    config["llm"]["base_url"] = "https://api.openai.com"
    response = _put(owner_client, config, body["revision"])
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "external_url_forbidden"


# ---------- 连接测试 ----------


def test_test_endpoint_shape(owner_client: TestClient) -> None:
    response = owner_client.post("/api/settings/models/test", json={"sections": ["ocr"]})
    assert response.status_code == 200, response.text
    results = response.json()["results"]
    assert set(results) == {"ocr"}
    assert isinstance(results["ocr"]["ok"], bool)
    assert results["ocr"]["latency_ms"] >= 0


def test_test_endpoint_dead_rerank_reports_failure(owner_client: TestClient) -> None:
    body = _current_config(owner_client)
    config = body["config"]
    config["rerank"]["base_url"] = "http://127.0.0.1:9"  # 死端口
    config["rerank"]["timeout_s"] = 1
    response = owner_client.post(
        "/api/settings/models/test", json={"sections": ["rerank"], "config": config}
    )
    assert response.status_code == 200, response.text
    result = response.json()["results"]["rerank"]
    assert result["ok"] is False
    assert result["latency_ms"] < 5000  # 单项超时受配置约束，不拖死请求

    # 连接失败不阻止保存
    saved = _put(owner_client, config, body["revision"])
    assert saved.status_code == 200


def test_test_endpoint_rejects_external(owner_client: TestClient) -> None:
    body = _current_config(owner_client)
    config = body["config"]
    config["embed"]["base_url"] = "https://api.openai.com"
    response = owner_client.post(
        "/api/settings/models/test", json={"sections": ["embed"], "config": config}
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "external_url_forbidden"


# ---------- 配置生效（下一条请求用新配置，无需重启） ----------


def test_saved_config_drives_client_construction(
    owner_client: TestClient, db_session: Session
) -> None:
    household = db_session.query(Household).first()
    assert household is not None

    body = _current_config(owner_client)
    before = load_config(db_session, household.id)
    client_before = get_client_for(before)

    config = body["config"]
    config["llm"]["temperature"] = 0.7
    config["llm"]["timeout_s"] = 9
    config["rerank"]["top_n"] = 3
    config["rerank"]["timeout_s"] = 2
    assert _put(owner_client, config, body["revision"]).status_code == 200

    after = load_config(db_session, household.id)
    assert after.revision == before.revision + 1
    client_after = get_client_for(after)
    assert client_after is not client_before, "revision 变化必须换客户端"
    assert client_after.temperature == 0.7
    assert client_after.llm_timeout == 9
    reranker = get_reranker_for(after)
    assert reranker.timeout == 2
    assert after.values.rerank.top_n == 3


# ---------- 嵌入模型隔离与重建索引 ----------


def _mark_chunks_stale(db: Session, document_id: str) -> int:
    result = db.execute(
        update(Chunk).where(Chunk.document_id == document_id).values(model_rev="old-embed-model")
    )
    db.commit()
    return result.rowcount  # type: ignore[return-value]


@requires_ollama
def test_embed_model_change_isolates_dense_and_reindex_restores(
    owner_client: TestClient, uploaded_doc: dict, db_session: Session
) -> None:
    document_id = uploaded_doc["document_id"]
    document = db_session.get(Document, document_id)
    assert document is not None
    household_id, member_id = document.household_id, document.member_id

    stale = _mark_chunks_stale(db_session, document_id)
    assert stale > 0
    db_session.expire_all()

    body = _current_config(owner_client)
    assert body["embed_stale_chunks"] == stale

    # 旧向量不得参与 dense：dense_hits 直接为空，只剩字面召回并标 embedding_stale
    from app.models.ollama import get_client
    from app.retrieve.search import dense_hits

    dense = dense_hits(db_session, household_id, member_id, "肌酐是多少", get_client())
    assert dense == [], "model_rev 不匹配的旧向量必须被排除"
    result = hybrid_hits(db_session, household_id, member_id, "肌酐是多少")
    assert result.used_dense is True
    assert "embedding_stale" in result.degradations

    # 重建索引：状态机推进到 done，model_rev 全部回到当前模型
    response = owner_client.post("/api/settings/models/reindex")
    assert response.status_code == 202, response.text
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        status = owner_client.get("/api/settings/models/reindex").json()
        if status["state"] != "running":
            break
        time.sleep(0.2)
    assert status["state"] == "done", status
    assert status["total"] == stale
    assert status["done"] == stale

    db_session.expire_all()
    chunks = db_session.query(Chunk).filter(Chunk.document_id == document_id).all()
    assert all(chunk.model_rev == get_settings().embed_model for chunk in chunks)
    assert all(chunk.dense is not None for chunk in chunks)

    restored = hybrid_hits(db_session, household_id, member_id, "肌酐是多少")
    assert "embedding_stale" not in restored.degradations
    assert restored.hits, "重建后 dense 必须恢复"


def test_reindex_status_requires_owner(
    client: TestClient, owner_client: TestClient, member_user: dict
) -> None:
    member_session = _login(client, member_user["email"], member_user["password"])
    assert member_session.get("/api/settings/models/reindex").status_code == 403
