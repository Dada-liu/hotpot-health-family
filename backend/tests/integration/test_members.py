"""成员档案：CRUD、确认删除、越权隔离。"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.store.models import Document, LabResult, Member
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


def test_patch_and_delete(owner_client: TestClient) -> None:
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


def test_delete_member_cleans_documents_and_labs(
    owner_client: TestClient, lab_pdf: bytes, db_session: Session
) -> None:
    member_id = _create(owner_client, name="张建国").json()["id"]
    uploaded = owner_client.post(
        "/api/documents",
        data={"member_id": member_id},
        files={"file": ("lab.pdf", lab_pdf, "application/pdf")},
    )
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()["document_id"]
    document = db_session.get(Document, document_id)
    assert document is not None
    stored_file = Path(document.file_path)
    assert stored_file.exists()

    deleted = owner_client.delete(f"/api/members/{member_id}", params={"confirm_name": "张建国"})
    assert deleted.status_code == 204

    db_session.expire_all()
    assert db_session.get(Member, member_id) is None
    assert db_session.get(Document, document_id) is None
    assert (
        db_session.scalar(
            select(func.count()).select_from(LabResult).where(LabResult.member_id == member_id)
        )
        == 0
    )
    assert not stored_file.exists()
    assert owner_client.get(f"/api/members/{member_id}").status_code == 404


def _login(app: TestClient, email: str, password: str) -> TestClient:
    client = TestClient(app)
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    client.headers.update({"X-CSRF-Token": client.cookies.get("fhk_csrf")})
    return client


def test_member_role_cannot_see_others(
    owner_client: TestClient, member_user: dict[str, str]
) -> None:
    father_id = _create(owner_client, name="张建国").json()["id"]

    other = _login(owner_client.app, member_user["email"], member_user["password"])

    visible = other.get("/api/members")
    assert visible.status_code == 200
    assert [m["id"] for m in visible.json()] == [member_user["member_id"]]

    assert other.get(f"/api/members/{father_id}").status_code == 404
    assert other.post("/api/members", json={"name": "李四", "relation": "本人"}).status_code == 403
    assert (
        other.delete(f"/api/members/{father_id}", params={"confirm_name": "张建国"}).status_code
        == 403
    )


def test_member_role_can_patch_only_self(
    owner_client: TestClient, member_user: dict[str, str]
) -> None:
    father_id = _create(owner_client, name="张建国").json()["id"]
    client = _login(owner_client.app, member_user["email"], member_user["password"])

    own = client.patch(f"/api/members/{member_user['member_id']}", json={"note": "腰椎不好"})
    assert own.status_code == 200, own.text
    assert own.json()["note"] == "腰椎不好"

    # 他人成员按防枚举约定返回 404（docs/09 第 4 节），权限上不生效
    other = client.patch(f"/api/members/{father_id}", json={"note": "越权修改"})
    assert other.status_code == 404
    assert other.json()["error"]["code"] == "not_found"


def test_viewer_role_cannot_patch(owner_client: TestClient, viewer_user: dict[str, str]) -> None:
    member_id = _create(owner_client).json()["id"]
    client = _login(owner_client.app, viewer_user["email"], viewer_user["password"])
    response = client.patch(f"/api/members/{member_id}", json={"note": "只读越权"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden_role"


def test_minor_requires_birth_date(owner_client: TestClient) -> None:
    response = _create(owner_client, name="张一诺", relation="女儿", is_minor=True)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_argument"


def test_patch_minor_requires_birth_date(owner_client: TestClient) -> None:
    member_id = _create(owner_client, name="张一诺", relation="女儿").json()["id"]

    missing = owner_client.patch(f"/api/members/{member_id}", json={"is_minor": True})
    assert missing.status_code == 400
    assert missing.json()["error"]["code"] == "invalid_argument"

    ok = owner_client.patch(
        f"/api/members/{member_id}", json={"is_minor": True, "birth_date": "2018-05-01"}
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["is_minor"] is True
    assert ok.json()["birth_date"] == "2018-05-01"


def test_patch_birth_date_not_future(owner_client: TestClient) -> None:
    member_id = _create(owner_client).json()["id"]
    response = owner_client.patch(f"/api/members/{member_id}", json={"birth_date": "2999-01-01"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_argument"
