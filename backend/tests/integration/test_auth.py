"""认证闭环：初始化、登录、失败锁定、会话失效、登出。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import OWNER, requires_db

pytestmark = requires_db


def test_healthz(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["db"] == "ok"
    assert response.headers["X-Request-ID"].startswith("req_")


def test_bootstrap_login_flow(client: TestClient) -> None:
    assert client.get("/api/auth/me").status_code == 401

    created = client.post("/api/auth/bootstrap", json=OWNER)
    assert created.status_code == 201
    body = created.json()
    assert body["user"]["role"] == "owner"
    assert body["csrf_token"] == client.cookies.get("fhk_csrf")

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == OWNER["email"]

    # 二次初始化被拒绝
    again = client.post("/api/auth/bootstrap", json=OWNER)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "already_initialized"


def test_login_wrong_password_then_lock(client: TestClient) -> None:
    client.post("/api/auth/bootstrap", json=OWNER)
    bad = {"email": OWNER["email"], "password": "wrong-pass-123"}

    for _ in range(5):
        response = client.post("/api/auth/login", json=bad)
        assert response.status_code == 401

    locked = client.post("/api/auth/login", json=bad)
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "account_locked"

    ok = client.post(
        "/api/auth/login", json={"email": OWNER["email"], "password": OWNER["password"]}
    )
    assert ok.status_code == 429


def test_logout_clears_session(client: TestClient) -> None:
    client.post("/api/auth/bootstrap", json=OWNER)
    token = client.cookies.get("fhk_csrf")
    assert client.post("/api/auth/logout", headers={"X-CSRF-Token": token}).status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_write_without_csrf_is_rejected(client: TestClient) -> None:
    response = client.post("/api/auth/bootstrap", json=OWNER)
    assert response.status_code == 201
    # CSRF 中间件对登录/初始化豁免，但成员写入不豁免
    denied = client.post("/api/members", json={"name": "张三", "relation": "本人"})
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "forbidden_csrf"


def test_logout_all_invalidates_other_sessions(owner_client: TestClient) -> None:
    """登出全部：别的设备拿旧 Cookie 也必须失效。"""
    other = TestClient(owner_client.app)
    other.cookies.update(owner_client.cookies)
    assert other.get("/api/auth/me").status_code == 200

    response = owner_client.post("/api/auth/logout-all")
    assert response.status_code == 204, response.text

    assert other.get("/api/auth/me").status_code == 401
    assert owner_client.get("/api/auth/me").status_code == 401
