"""OCR 客户端：RapidOCR（onnxruntime 本地推理，自带 PP-OCR 中文模型）。

未安装或初始化失败抛 ModelUnavailable，调用方把页面留在 need_ocr。
接口：ocr_image(png_bytes) -> [(text, [x0,y0,x1,y1], conf)]，坐标为图片像素。
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from app.models.ollama import ModelUnavailable

logger = logging.getLogger(__name__)

# OCR 常把一位数识别成带空格的片段（"１１ 2"→112、"5 7 - 9 7"→57-97），
# 在引擎出口把数字组内部的空白收掉；全半角归一一并做掉（NFKC）。
_DIGIT_GAP = re.compile(r"(?<=[0-9])\s+(?=[0-9.\-–—~～])")


def _clean(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text)
    return _DIGIT_GAP.sub("", normalized)


@dataclass
class OcrLine:
    text: str
    bbox: list[float]  # 图片像素坐标 [x0,y0,x1,y1]
    conf: float


class RapidOcrEngine:
    """RapidOCR 薄封装。PP-OCRv4 中文模型随包自带，首次使用自动解压到用户缓存。"""

    def __init__(self) -> None:
        try:
            from rapidocr import RapidOCR
        except ImportError as exc:
            raise ModelUnavailable("rapidocr 未安装") from exc
        try:
            self._engine: Any = RapidOCR()
        except Exception as exc:  # noqa: BLE001 — 模型文件损坏等初始化失败按不可用处理
            raise ModelUnavailable(f"rapidocr 初始化失败: {type(exc).__name__}") from exc

    def ocr_image(self, png_bytes: bytes) -> list[OcrLine]:
        try:
            output = self._engine(png_bytes)
        except Exception as exc:  # noqa: BLE001
            raise ModelUnavailable(f"ocr 推理失败: {type(exc).__name__}") from exc
        # rapidocr v3 返回 RapidOCROutput：boxes(四点) / txts / scores 平行数组。
        # 无文本的页（空白扫描）三者可能为 None，按"没有识别出行"处理。
        if output.boxes is None or output.txts is None:
            return []
        scores = output.scores if output.scores is not None else [0.0] * len(output.txts)
        lines: list[OcrLine] = []
        for box, text, score in zip(output.boxes, output.txts, scores, strict=True):
            xs = [float(p[0]) for p in box]
            ys = [float(p[1]) for p in box]
            text = _clean(str(text))
            if text:
                lines.append(
                    OcrLine(
                        text=text,
                        bbox=[min(xs), min(ys), max(xs), max(ys)],
                        conf=float(score),
                    )
                )
        return lines


_engine: RapidOcrEngine | None = None


def get_engine() -> RapidOcrEngine:
    global _engine
    if _engine is None:
        _engine = RapidOcrEngine()
    return _engine


def reset_engine() -> None:
    global _engine
    _engine = None
