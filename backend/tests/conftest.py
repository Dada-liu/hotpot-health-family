"""测试环境：真实 PostgreSQL（FHK_TEST_DB_URL），不可达则跳过集成测试。"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

os.environ.setdefault("FHK_SECRET_KEY", "test-secret-key-" + "0" * 32)
os.environ.setdefault("FHK_ENV", "test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

TEST_DB_URL = os.environ.get("FHK_TEST_DB_URL", "")
if TEST_DB_URL:
    os.environ["FHK_DB_URL"] = TEST_DB_URL

from app.core.db import get_session_factory, reset_engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import create_app  # noqa: E402
from app.store.models import AppUser, Base, Household, Member  # noqa: E402

OWNER = {"household_name": "张家", "email": "owner@example.com", "password": "family2026ok"}


def _db_reachable(url: str) -> bool:
    try:
        engine = create_engine(url, connect_args={"connect_timeout": 2})
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
        return True
    except Exception:  # noqa: BLE001
        return False


requires_db = pytest.mark.skipif(
    not TEST_DB_URL or not _db_reachable(TEST_DB_URL),
    reason="需要 PostgreSQL：设置 FHK_TEST_DB_URL 并启动 db",
)


@pytest.fixture(scope="session", autouse=True)
def _prepare_database():
    if not TEST_DB_URL or not _db_reachable(TEST_DB_URL):
        yield
        return
    engine = create_engine(TEST_DB_URL)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    engine.dispose()
    yield
    reset_engine()


@pytest.fixture(autouse=True)
def _clean_tables():
    if not TEST_DB_URL or not _db_reachable(TEST_DB_URL):
        yield
        return
    reset_engine()
    session = get_session_factory()()
    try:
        session.execute(text("TRUNCATE TABLE app_user, member, household RESTART IDENTITY CASCADE"))
        session.commit()
    finally:
        session.close()
    yield


@pytest.fixture
def client():
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


def _csrf(client: TestClient) -> dict[str, str]:
    token = client.cookies.get("fhk_csrf")
    return {"X-CSRF-Token": token} if token else {}


@pytest.fixture
def owner_client(client: TestClient) -> TestClient:
    response = client.post("/api/auth/bootstrap", json=OWNER)
    assert response.status_code == 201, response.text
    client.headers.update(_csrf(client))
    return client


@pytest.fixture
def db_session() -> Session:
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def member_user(db_session: Session, owner_client: TestClient) -> dict[str, str]:
    """在张家里建一个成员李秀兰，并给一个 member 角色账号。"""
    household = db_session.query(Household).first()
    assert household is not None
    member = Member(
        id="mem_test_mother",
        household_id=household.id,
        name="李秀兰",
        relation="母亲",
        sex="female",
    )
    user = AppUser(
        id="usr_test_mother",
        household_id=household.id,
        email="mother@example.com",
        password_hash=hash_password("mother2026ok"),
        role="member",
        member_id=member.id,
    )
    db_session.add_all([member, user])
    db_session.commit()
    return {"email": user.email, "password": "mother2026ok", "member_id": member.id}
