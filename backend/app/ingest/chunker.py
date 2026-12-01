"""分块：按块边界累积到目标长度，保留页码与 bbox 以便高亮。"""

from __future__ import annotations

from dataclasses import dataclass

from app.ingest.pdf import ParsedPage

TARGET_CHARS = 320
MAX_CHARS = 640


@dataclass
class BuiltChunk:
    text: str
    page_no: int
    bbox: list[float] | None
    char_start: int
    char_end: int


def _union(boxes: list[list[float]]) -> list[float] | None:
    if not boxes:
        return None
    return [
        min(box[0] for box in boxes),
        min(box[1] for box in boxes),
        max(box[2] for box in boxes),
        max(box[3] for box in boxes),
    ]


def build_chunks(page: ParsedPage, target: int = TARGET_CHARS) -> list[BuiltChunk]:
    chunks: list[BuiltChunk] = []
    buffer: list[str] = []
    boxes: list[list[float]] = []
    start = 0
    cursor = 0
    length = 0

    def flush(end: int) -> None:
        nonlocal buffer, boxes, length, start
        if not buffer:
            return
        text = "\n".join(buffer).strip()
        if text:
            chunks.append(
                BuiltChunk(
                    text=text,
                    page_no=page.page_no,
                    bbox=_union(boxes),
                    char_start=start,
                    char_end=end,
                )
            )
        buffer = []
        boxes = []
        length = 0

    for block in page.blocks:
        segment = block.text.strip()
        if not segment:
            continue
        if length and length + len(segment) > MAX_CHARS:
            flush(cursor)
            start = cursor + 1
        if not buffer:
            start = cursor
        buffer.append(segment)
        boxes.append(block.bbox)
        length += len(segment) + 1
        cursor += len(segment) + 1
        if length >= target:
            flush(cursor - 1)
            start = cursor
    flush(cursor)
    return chunks
