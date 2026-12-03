"""图片上传集成测试：转 PDF 后走 OCR 出指标、多页 TIFF、伪格式与超限拦截。

需要真实 PostgreSQL；OCR 用例需要 rapidocr 可用，HEIC 用例需要 pillow-heif。
"""

from __future__ import annotations

import io

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session

from app.models.ocr import ModelUnavailable, get_engine
from app.store.models import Document, DocumentPage, LabResult
from tests.conftest import make_scan_lab_pdf, requires_db

pytestmark = requires_db


def _ocr_available() -> bool:
    try:
        get_engine()
        return True
    except ModelUnavailable:
        return False


requires_ocr = pytest.mark.skipif(not _ocr_available(), reason="需要 rapidocr 可用")


def _scan_png() -> bytes:
    """把扫描化验单首页渲染成 PNG（200 DPI），作为各格式的源图。"""
    with pymupdf.open(stream=make_scan_lab_pdf(), filetype="pdf") as doc:
        pixmap = doc[0].get_pixmap(dpi=200)
    return pixmap.tobytes("png")


def _scan_image(fmt: str) -> bytes:
    img = Image.open(io.BytesIO(_scan_png())).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, fmt)
    return buf.getvalue()


def _heic_image() -> bytes:
    pillow_heif = pytest.importorskip("pillow_heif")
    pillow_heif.register_heif_opener()
    img = Image.open(io.BytesIO(_scan_png())).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "HEIF")
    return buf.getvalue()


def _upload(client: TestClient, member_id: str, filename: str, data: bytes, mime: str):
    return client.post(
        "/api/documents",
        data={"member_id": member_id},
        files={"file": (filename, data, mime)},
    )


def _assert_indexed_with_labs(db_session: Session, document_id: str) -> None:
    document = db_session.get(Document, document_id)
    assert document is not None
    assert document.status == "indexed", f"图片应能解析入库: {document.error_code}"
    assert document.mime == "application/pdf"

    page = db_session.get(DocumentPage, (document_id, 1))
    assert page is not None and page.route == "ocr"

    rows = (
        db_session.query(LabResult)
        .filter(LabResult.document_id == document_id, LabResult.analyte_id.is_not(None))
        .all()
    )
    assert len(rows) >= 3, f"图片 OCR 应抽出至少 3 个指标，实际 {len(rows)}"
    for row in rows:
        assert row.bbox is not None
        x0, y0, x1, y1 = row.bbox
        assert x0 >= 0 and y0 >= 0, f"bbox 出界: {row.bbox}"
        assert x1 <= page.width_pt + 1 and y1 <= page.height_pt + 1, f"bbox 出界: {row.bbox}"


@requires_ocr
@pytest.mark.parametrize(
    "filename,mime,fmt",
    [
        ("report.png", "image/png", "PNG"),
        ("report.jpg", "image/jpeg", "JPEG"),
        ("report.webp", "image/webp", "WEBP"),
    ],
)
def test_image_upload_extracts_lab_rows(
    owner_client: TestClient,
    owner_member: str,
    db_session: Session,
    filename: str,
    mime: str,
    fmt: str,
) -> None:
    response = _upload(owner_client, owner_member, filename, _scan_image(fmt), mime)
    assert response.status_code == 201, response.text
    document_id = response.json()["document_id"]
    _assert_indexed_with_labs(db_session, document_id)

    page_image = owner_client.get(f"/api/documents/{document_id}/pages/1.png")
    assert page_image.status_code == 200
    assert page_image.headers["content-type"] == "image/png"


@requires_ocr
def test_multi_page_tiff_keeps_page_count(
    owner_client: TestClient, owner_member: str, db_session: Session
) -> None:
    img = Image.open(io.BytesIO(_scan_png())).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "TIFF", save_all=True, append_images=[img.copy()])
    response = _upload(owner_client, owner_member, "report.tiff", buf.getvalue(), "image/tiff")
    assert response.status_code == 201, response.text
    document_id = response.json()["document_id"]

    document = db_session.get(Document, document_id)
    assert document is not None and document.status == "indexed"
    assert document.page_count == 2
    pages = db_session.query(DocumentPage).filter_by(document_id=document_id).all()
    assert len(pages) == 2


@requires_ocr
def test_heic_upload(owner_client: TestClient, owner_member: str, db_session: Session) -> None:
    data = _heic_image()
    # iPhone 直出的 HEIC 常被浏览器标成 octet-stream，后端按 magic 识别
    response = _upload(owner_client, owner_member, "photo.heic", data, "application/octet-stream")
    assert response.status_code == 201, response.text
    _assert_indexed_with_labs(db_session, response.json()["document_id"])


def test_fake_jpg_rejected(owner_client: TestClient, owner_member: str) -> None:
    response = _upload(owner_client, owner_member, "fake.jpg", "这不是图片".encode(), "image/jpeg")
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_media"


def test_extension_mismatch_rejected(owner_client: TestClient, owner_member: str) -> None:
    # 内容是 PNG 但扩展名是 .jpg
    response = _upload(
        owner_client, owner_member, "mismatch.jpg", _scan_image("PNG"), "image/jpeg"
    )
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_media"


def test_oversize_upload_rejected(owner_client: TestClient, owner_member: str) -> None:
    big = b"\xff\xd8\xff" + b"0" * (26 * 1024 * 1024)
    response = _upload(owner_client, owner_member, "big.jpg", big, "image/jpeg")
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "file_too_large"
