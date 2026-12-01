"""成员档案：CRUD、确认删除、越权隔离。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import requires_db

pytestmark = requires_db


def _create(client: TestClient, **overrides):
    payload = {"name": "张建国", "relation": "父亲", "sex": "male", "aliases": ["我爸"]}
    payload.update(overrides)
    return client.post("/api/members", json=payload)


def test_create_and_list(owner_client: TestClient) -> None:
    created = _create(owner_client)
    assert created.status_code == 201, created.text
    member = created.json()
    assert member["id"].startswith("mem_")
    assert member["aliases"] == ["我爸"]

    listed = owner_client.get("/api/members")
    assert listed.status_code == 200
    assert [m["name"] for m in listed.json()] == ["张建国"]


def test_patch_and_soft_delete(owner_client: TestClient) -> None:
    member_id = _create(owner_client).json()["id"]

    patched = owner_client.patch(f"/api/members/{member_id}", json={"note": "高血压，服药中"})
    assert patched.status_code == 200
    assert patched.json()["note"] == "高血压，服药中"

    assert owner_client.delete(f"/api/members/{member_id}").status_code == 400  # 缺 confirm_name
    assert (
        owner_client.delete(
            f"/api/members/{member_id}", params={"confirm_name": "错误姓名"}
        ).status_code
        == 400
    )
    assert (
        owner_client.delete(
            f"/api/members/{member_id}", params={"confirm_name": "张建国"}
        ).status_code
        == 204
    )
    assert owner_client.get("/api/members").json() == []
    assert owner_client.get(f"/api/members/{member_id}").status_code == 404


def test_member_role_cannot_see_others(
    owner_client: TestClient, member_user: dict[str, str]
) -> None:
    father_id = _create(owner_client, name="张建国").json()["id"]

    other = TestClient(owner_client.app)
    login = other.post(
        "/api/auth/login",
        json={"email": member_user["email"], "password": member_user["password"]},
    )
    assert login.status_code == 200, login.text
    other.headers.update({"X-CSRF-Token": other.cookies.get("fhk_csrf")})

    visible = other.get("/api/members")
    assert visible.status_code == 200
    assert [m["id"] for m in visible.json()] == [member_user["member_id"]]

    assert other.get(f"/api/members/{father_id}").status_code == 404
    assert other.post("/api/members", json={"name": "李四", "relation": "本人"}).status_code == 403
    assert (
        other.delete(f"/api/members/{father_id}", params={"confirm_name": "张建国"}).status_code
        == 403
    )


def test_minor_requires_birth_date(owner_client: TestClient) -> None:
    response = _create(owner_client, name="张一诺", relation="女儿", is_minor=True)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_argument"
