"""图片转 PDF：sniff、EXIF 方向、多帧 TIFF、像素上限、坏图、HEIC 解码器缺失。"""

from __future__ import annotations

import io

import pymupdf
import pytest
from PIL import Image

from app.core.errors import AppError
from app.ingest import image as image_module
from app.ingest.image import images_to_pdf, sniff_kind


def _png_bytes(size: tuple[int, int] = (800, 600), mode: str = "RGB") -> bytes:
    img = Image.new(mode, size, (255, 255, 255) if mode == "RGB" else (0, 0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _pdf_page_sizes(pdf: bytes) -> list[tuple[float, float]]:
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        return [(page.rect.width, page.rect.height) for page in doc]


def test_sniff_kind() -> None:
    assert sniff_kind(b"%PDF-1.7 xxx") == "pdf"
    assert sniff_kind(b"\xff\xd8\xff\xe0" + b"0" * 20) == "jpeg"
    assert sniff_kind(_png_bytes()) == "png"
    assert sniff_kind(b"RIFF\x10\x00\x00\x00WEBPVP8 ") == "webp"
    assert sniff_kind(b"BM" + b"0" * 20) == "bmp"
    assert sniff_kind(b"II*\x00" + b"0" * 20) == "tiff"
    assert sniff_kind(b"MM\x00*" + b"0" * 20) == "tiff"
    assert sniff_kind(b"\x00\x00\x00\x18ftypheic" + b"0" * 20) == "heic"
    assert sniff_kind("这不是图片".encode()) is None


def test_png_to_pdf_page_size_matches_200dpi() -> None:
    pdf = images_to_pdf(_png_bytes((1000, 500)), "png")
    ((width, height),) = _pdf_page_sizes(pdf)
    assert width == pytest.approx(1000 / 200 * 72, abs=0.5)
    assert height == pytest.approx(500 / 200 * 72, abs=0.5)


def test_exif_orientation_transposed() -> None:
    # EXIF orientation=6（需顺时针转 90°）：300x500 竖图应转成横版页面
    img = Image.new("RGB", (300, 500), (200, 200, 200))
    exif = Image.Exif()
    exif[0x0112] = 6
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    pdf = images_to_pdf(buf.getvalue(), "jpeg")
    ((width, height),) = _pdf_page_sizes(pdf)
    assert width > height


def test_rgba_flattens_without_error() -> None:
    pdf = images_to_pdf(_png_bytes((100, 100), mode="RGBA"), "png")
    assert len(_pdf_page_sizes(pdf)) == 1


def test_multi_frame_tiff_writes_all_pages() -> None:
    frames = [
        Image.new("RGB", (400, 300), (255, 0, 0)),
        Image.new("RGB", (400, 300), (0, 0, 255)),
    ]
    buf = io.BytesIO()
    frames[0].save(buf, "TIFF", save_all=True, append_images=frames[1:])
    pdf = images_to_pdf(buf.getvalue(), "tiff")
    assert len(_pdf_page_sizes(pdf)) == 2


def test_oversize_pixels_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(image_module, "MAX_PIXELS", 100)
    with pytest.raises(AppError) as excinfo:
        images_to_pdf(_png_bytes((20, 20)), "png")
    assert excinfo.value.code == "image_too_large"
    assert excinfo.value.status_code == 400


def test_broken_image_rejected() -> None:
    with pytest.raises(AppError) as excinfo:
        images_to_pdf(b"\x89PNG\r\n\x1a\n" + b"broken", "png")
    assert excinfo.value.status_code == 400


def test_heic_without_decoder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(image_module, "HEIF_READY", False)
    with pytest.raises(AppError) as excinfo:
        images_to_pdf(b"\x00\x00\x00\x18ftypheic" + b"0" * 32, "heic")
    assert excinfo.value.status_code == 415
    assert "HEIC" in excinfo.value.message
