"""测试环境：真实 PostgreSQL（FHK_TEST_DB_URL），不可达则跳过集成测试。"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

os.environ.setdefault("FHK_SECRET_KEY", "test-secret-key-" + "0" * 32)
os.environ.setdefault("FHK_ENV", "test")
os.environ.setdefault("FHK_DATA_DIR", tempfile.mkdtemp(prefix="fhk-test-data-"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

TEST_DB_URL = os.environ.get("FHK_TEST_DB_URL", "")
if TEST_DB_URL:
    os.environ["FHK_DB_URL"] = TEST_DB_URL

from app.core.db import get_session_factory, reset_engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.ingest.seed import seed_analytes  # noqa: E402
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
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    engine.dispose()

    reset_engine()
    session = get_session_factory()()
    try:
        seed_analytes(session)
    finally:
        session.close()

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
        session.execute(
            text(
                "TRUNCATE TABLE job, qa_trace, app_user, member, household, audit_log "
                "RESTART IDENTITY CASCADE"
            )
        )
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


@pytest.fixture
def viewer_user(db_session: Session, owner_client: TestClient) -> dict[str, str]:
    """在张家里建一个 viewer 角色账号（不绑定成员）。"""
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


# ---------- M1：测试用 PDF 生成 ----------


def make_lab_pdf(
    lines: list[str] | None = None, title: str = "示例市第一人民医院 检验报告"
) -> bytes:
    """生成一份带文本层的单页 PDF，用来替代真实化验单。"""
    import pymupdf

    body = lines or [
        "姓名：王建国    性别：男    年龄：69",
        "检验日期：2026-03-15    科室：检验科",
        "项目                结果        参考范围        单位",
        "肌酐                112         57-97      μmol/L   ↑",
        "总胆固醇            6.8         3.1-5.2    mmol/L   ↑",
        "空腹血糖            5.4         3.9-6.1    mmol/L",
        "建议：低盐低脂饮食，三个月后复查。",
    ]
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 72), title, fontname="china-s", fontsize=14)
    y = 110
    for line in body:
        page.insert_text((72, y), line, fontname="china-s", fontsize=11)
        y += 22
    data = doc.tobytes()
    doc.close()
    return data


def make_blank_pdf() -> bytes:
    import pymupdf

    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture
def lab_pdf() -> bytes:
    return make_lab_pdf()


@pytest.fixture
def blank_pdf() -> bytes:
    return make_blank_pdf()


def make_scan_lab_pdf(lines: list[str] | None = None) -> bytes:
    """生成纯图片 PDF（无文本层）：先排版文本页，渲染成位图再嵌回单页 PDF。"""
    import pymupdf

    source = pymupdf.open(stream=make_lab_pdf(lines), filetype="pdf")
    pixmap = source[0].get_pixmap(dpi=200)
    rect = source[0].rect
    target = pymupdf.open()
    page = target.new_page(width=rect.width, height=rect.height)
    page.insert_image(page.rect, pixmap=pixmap)
    data = target.tobytes()
    target.close()
    source.close()
    return data


@pytest.fixture
def scan_lab_pdf() -> bytes:
    return make_scan_lab_pdf()


@pytest.fixture
def owner_member(owner_client: TestClient, db_session: Session) -> str:
    response = owner_client.post(
        "/api/members",
        json={"name": "王建国", "relation": "父亲", "sex": "male", "birth_date": "1957-09-12"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.fixture
def uploaded_doc(owner_client: TestClient, owner_member: str, lab_pdf: bytes) -> dict:
    response = owner_client.post(
        "/api/documents",
        data={"member_id": owner_member},
        files={"file": ("lab.pdf", lab_pdf, "application/pdf")},
    )
    assert response.status_code == 201, response.text
    return response.json()
