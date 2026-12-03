"""图片上传：magic 嗅探 + 转多页 PDF，复用 PDF 主管线（OCR、bbox、页图渲染）。

流程：Pillow 打开并 verify → exif_transpose（手机拍照方向）→ 去 alpha 白底合成
→ RGB → 像素上限/降采样 → 按 200 DPI 换算页面尺寸写入多页 PDF。
"""

from __future__ import annotations

import io
import logging

from PIL import Image, ImageOps, ImageSequence, UnidentifiedImageError

from app.core.errors import AppError

logger = logging.getLogger(__name__)

MAX_PIXELS = 50_000_000  # 50MP 上限，防 decompression bomb
MAX_EDGE = 3000  # 超大图最长边降采样
PDF_DPI = 200  # 页面尺寸按 200 DPI 换算成点，OCR 渲染/bbox 比例与文本层 PDF 一致

# 让 Pillow 在解码阶段就对超大图抛 DecompressionBombError
Image.MAX_IMAGE_PIXELS = MAX_PIXELS

try:
    from pillow_heif import register_heif_opener  # type: ignore[import-untyped]
except ImportError:  # 依赖缺失时给明确错误，不 500
    register_heif_opener = None

HEIF_READY = register_heif_opener is not None
if register_heif_opener is not None:
    register_heif_opener()

# 格式 → (允许的扩展名, 展示名)
IMAGE_KINDS: dict[str, tuple[set[str], str]] = {
    "jpeg": ({".jpg", ".jpeg"}, "JPG"),
    "png": ({".png"}, "PNG"),
    "webp": ({".webp"}, "WebP"),
    "bmp": ({".bmp"}, "BMP"),
    "tiff": ({".tif", ".tiff"}, "TIFF"),
    "heic": ({".heic", ".heif"}, "HEIC"),
}

_HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"}


def sniff_kind(data: bytes) -> str | None:
    """按 magic bytes 判定真实格式（content-type 不可信，浏览器常给 octet-stream）。"""
    if data.startswith(b"%PDF"):
        return "pdf"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data.startswith(b"BM"):
        return "bmp"
    if data.startswith((b"II*\x00", b"MM\x00*")):
        return "tiff"
    if len(data) >= 12 and data[4:8] == b"ftyp" and data[8:12] in _HEIC_BRANDS:
        return "heic"
    return None


def _normalize_frame(frame: Image.Image) -> Image.Image:
    """去 alpha（白底合成）并转 RGB；超限时降采样。"""
    if frame.width * frame.height > MAX_PIXELS:
        raise AppError(
            "image_too_large",
            f"图片像素超过 {MAX_PIXELS // 10_000_000}000 万上限，请压缩后再导入",
            status_code=400,
        )
    if frame.mode in ("RGBA", "LA") or (frame.mode == "P" and "transparency" in frame.info):
        rgba = frame.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.split()[-1])
        frame = background
    elif frame.mode != "RGB":
        frame = frame.convert("RGB")
    if max(frame.size) > MAX_EDGE:
        scale = MAX_EDGE / max(frame.size)
        frame = frame.resize(
            (max(1, round(frame.width * scale)), max(1, round(frame.height * scale))),
            Image.Resampling.LANCZOS,
        )
    return frame


def images_to_pdf(data: bytes, kind: str) -> bytes:
    """把单张/多帧图片转成多页 PDF；每页尺寸 = 像素 / 200 DPI（单位：点）。"""
    if kind == "heic" and not HEIF_READY:
        raise AppError(
            "unsupported_media",
            "暂不支持 HEIC：服务端未安装 pillow-heif 解码器",
            status_code=415,
        )
    try:
        source = Image.open(io.BytesIO(data))
    except Image.DecompressionBombError as exc:
        raise AppError("image_too_large", "图片像素超过 5000 万上限", status_code=400) from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise AppError("invalid_image", "图片文件损坏或无法解码", status_code=400) from exc

    pages: list[Image.Image] = []
    with source:
        try:
            for frame in ImageSequence.Iterator(source):
                transposed = ImageOps.exif_transpose(frame)
                pages.append(_normalize_frame(transposed.copy()))
        except (OSError, ValueError) as exc:
            raise AppError("invalid_image", "图片文件损坏或无法解码", status_code=400) from exc
    if not pages:
        raise AppError("invalid_image", "图片文件损坏或无法解码", status_code=400)

    out = io.BytesIO()
    pages[0].save(
        out,
        "PDF",
        save_all=True,
        append_images=pages[1:],
        resolution=PDF_DPI,
        quality=90,
    )
    logger.info("image converted kind=%s pages=%s bytes=%s", kind, len(pages), out.tell())
    return out.getvalue()
