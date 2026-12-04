"""把一份 PDF 从 uploaded 推到 indexed。同步执行，调用方负责事务边界。"""

from __future__ import annotations

import logging
import time

from sqlalchemy.orm import Session

from app.core.ids import new_id
from app.ingest.analyte import AnalyteDict, extract_rows
from app.ingest.chunker import build_chunks
from app.ingest.pdf import (
    ParsedBlock,
    ParsedPage,
    cjk_ratio,
    classify,
    find_date,
    find_org,
    is_thin,
    parse_pdf,
    render_pages,
)
from app.models.ocr import ModelUnavailable as OcrUnavailable
from app.models.ocr import OcrLine, get_engine
from app.models.ollama import ModelUnavailable, get_client_for
from app.settings.schema import OcrConfig
from app.settings.service import load_config
from app.store.models import (
    Block,
    Chunk,
    ChunkParent,
    Document,
    DocumentPage,
    IngestRun,
    LabResult,
)

logger = logging.getLogger(__name__)

PARSER = "pymupdf"
PARSER_VERSION = "1.28"


def _cluster_rows(lines: list[OcrLine]) -> list[OcrLine]:
    """OCR 逐框输出会把表格行拆成多框（名称/数值/区间分列），按纵坐标聚回成行。

    判定：两框 y 区间重叠 ≥ 较矮框的 60% 视为同一行；行内按 x 排序拼接。
    """
    rows: list[list[OcrLine]] = []
    for line in sorted(lines, key=lambda item: (item.bbox[1], item.bbox[0])):
        y0, y1 = line.bbox[1], line.bbox[3]
        height = max(y1 - y0, 1.0)
        placed = False
        for row in rows:
            row_y0 = min(item.bbox[1] for item in row)
            row_y1 = max(item.bbox[3] for item in row)
            overlap = min(y1, row_y1) - max(y0, row_y0)
            if overlap >= 0.6 * min(height, max(row_y1 - row_y0, 1.0)):
                row.append(line)
                placed = True
                break
        if not placed:
            rows.append([line])

    merged: list[OcrLine] = []
    for row in rows:
        row.sort(key=lambda item: item.bbox[0])
        merged.append(
            OcrLine(
                text=" ".join(item.text for item in row),
                bbox=[
                    min(item.bbox[0] for item in row),
                    min(item.bbox[1] for item in row),
                    max(item.bbox[2] for item in row),
                    max(item.bbox[3] for item in row),
                ],
                conf=min(item.conf for item in row),
            )
        )
    return merged


def _ocr_thin_pages(
    parsed_pages: list[ParsedPage], data: bytes, ocr_cfg: OcrConfig
) -> set[int]:
    """对文本层过薄的页跑 OCR，行框映射回 PDF 点坐标。返回走了 OCR 的页号。

    OCR 引擎不可用或单页识别失败时跳过该页（保持薄文本，最终由调用方按
    need_ocr 处理）；任何情况下不让异常冒泡进主流程。
    """
    thin = [page for page in parsed_pages if is_thin(page.text, ocr_cfg.min_text_chars)]
    if not thin:
        return set()
    try:
        engine = get_engine()
    except OcrUnavailable:
        logger.warning("ocr engine unavailable")
        return set()
    images = render_pages(data, [page.page_no for page in thin], dpi=ocr_cfg.dpi)
    ocr_routed: set[int] = set()
    for page in thin:
        image = images.get(page.page_no)
        if image is None:
            continue
        png, width_px, height_px = image
        try:
            lines = engine.ocr_image(png)
        except OcrUnavailable:
            logger.warning("ocr page failed doc page=%s", page.page_no)
            continue
        if not lines:
            continue
        lines = _cluster_rows(lines)
        scale_x = page.width_pt / width_px
        scale_y = page.height_pt / height_px
        page.blocks = [
            ParsedBlock(
                page_no=page.page_no,
                text=line.text,
                bbox=[
                    line.bbox[0] * scale_x,
                    line.bbox[1] * scale_y,
                    line.bbox[2] * scale_x,
                    line.bbox[3] * scale_y,
                ],
                reading_order=index,
                conf=line.conf,
            )
            for index, line in enumerate(lines)
        ]
        page.text = "\n".join(line.text for line in lines)
        ocr_routed.add(page.page_no)
    return ocr_routed


def _record_run(
    db: Session,
    document: Document,
    *,
    status: str,
    started: float,
    parsed: object | None = None,
    lab_rows: int = 0,
    avg_confidence: float | None = None,
    error_code: str | None = None,
) -> None:
    """记录一次解析的计数与耗时；只记元数据，不存正文。"""
    db.add(
        IngestRun(
            id=new_id("ing"),
            document_id=document.id,
            household_id=document.household_id,
            parser=document.parser or PARSER,
            parser_version=document.parser_version or PARSER_VERSION,
            status=status,
            page_count=getattr(parsed, "page_count", None),
            char_count=getattr(parsed, "char_count", 0) or 0,
            lab_rows=lab_rows,
            avg_confidence=avg_confidence,
            duration_ms=int((time.perf_counter() - started) * 1000),
            error_code=error_code,
        )
    )


def ingest_document(db: Session, document: Document, data: bytes) -> Document:
    started = time.perf_counter()
    parsed = None
    rows: list = []
    try:
        cfg = load_config(db, document.household_id)
        parsed = parse_pdf(data)
        document.parser = PARSER
        document.parser_version = PARSER_VERSION
        document.page_count = parsed.page_count

        if cfg.values.ocr.enabled:
            ocr_routed = _ocr_thin_pages(parsed.pages, data, cfg.values.ocr)
        else:
            ocr_routed = set()

        if parsed.char_count < cfg.values.ocr.min_text_chars or cjk_ratio(parsed.text) < 0.15:
            document.status = "needs_review"
            document.error_code = "need_ocr"
            _record_run(
                db,
                document,
                status="needs_review",
                started=started,
                parsed=parsed,
                error_code="need_ocr",
            )
            db.commit()
            return document

        document.doc_type, document.classify_conf = classify(parsed.text)
        document.org = find_org(parsed.text)
        document.doc_date = find_date(parsed.text)
        document.status = "parsed"

        for page in parsed.pages:
            db.add(
                DocumentPage(
                    document_id=document.id,
                    page_no=page.page_no,
                    width_pt=page.width_pt,
                    height_pt=page.height_pt,
                    route="ocr" if page.page_no in ocr_routed else "text",
                    text=page.text,
                )
            )
            for block in page.blocks:
                db.add(
                    Block(
                        id=new_id("blk"),
                        document_id=document.id,
                        page_no=block.page_no,
                        block_type=block.block_type,
                        bbox=block.bbox,
                        text=block.text,
                        conf=block.conf,
                        reading_order=block.reading_order,
                    )
                )

        dictionary = AnalyteDict.load(db)
        pages_for_rows = [
            (page.page_no, page.text, [(block.text, block.bbox) for block in page.blocks])
            for page in parsed.pages
        ]
        rows = extract_rows(pages_for_rows, dictionary)
        for row in rows:
            db.add(
                LabResult(
                    id=new_id("lr"),
                    household_id=document.household_id,
                    member_id=document.member_id,
                    document_id=document.id,
                    page_no=row.page_no,
                    bbox=row.bbox,
                    analyte_id=row.analyte_id,
                    analyte_name=row.analyte_name,
                    value_text=row.value_text,
                    value_num=row.value_num,
                    unit=row.unit,
                    ref_low=row.ref_low,
                    ref_high=row.ref_high,
                    flag=row.flag,
                    measured_at=document.doc_date,
                    confidence=row.confidence,
                    review_status="pending",
                    source_text=row.source_text,
                )
            )

        parent = ChunkParent(
            id=new_id("cp"),
            household_id=document.household_id,
            member_id=document.member_id,
            document_id=document.id,
            page_from=parsed.pages[0].page_no if parsed.pages else None,
            page_to=parsed.pages[-1].page_no if parsed.pages else None,
            heading_path=[],
            text=parsed.text[:20000],
            token_count=len(parsed.text) // 2,
        )
        db.add(parent)
        db.flush()

        chunk_count = 0
        pending_chunks: list[Chunk] = []
        for page in parsed.pages:
            for built in build_chunks(page):
                pending_chunks.append(
                    Chunk(
                        id=new_id("chk"),
                        parent_id=parent.id,
                        household_id=document.household_id,
                        member_id=document.member_id,
                        document_id=document.id,
                        document_version=document.document_version,
                        doc_type=document.doc_type,
                        doc_date=document.doc_date,
                        org=document.org,
                        page_no=built.page_no,
                        bbox=built.bbox,
                        char_start=built.char_start,
                        char_end=built.char_end,
                        heading_path=[],
                        text=built.text,
                        model_rev="none",
                    )
                )
                chunk_count += 1

        # 批量嵌入：失败可跳过（dense 留空走字面召回），不把整份文档搞失败
        try:
            embedder = get_client_for(cfg)
            batch_size = cfg.values.embed.batch_size
            for start in range(0, len(pending_chunks), batch_size):
                batch = pending_chunks[start : start + batch_size]
                vectors = embedder.embed([chunk.text for chunk in batch], dims=1024)
                for chunk, vector in zip(batch, vectors, strict=True):
                    if len(vector) == 1024:
                        chunk.dense = vector
                        chunk.model_rev = embedder.embed_model_rev
                    else:
                        logger.warning(
                            "embed dim mismatch doc=%s got=%s", document.id, len(vector)
                        )
        except ModelUnavailable:
            logger.warning("embed unavailable doc=%s, chunks left dense=None", document.id)
        for chunk in pending_chunks:
            db.add(chunk)

        document.status = "indexed"
        document.error_code = None
        document.review_status = "pending" if rows else "none"
        avg_confidence = (
            round(sum(row.confidence for row in rows) / len(rows), 4) if rows else None
        )
        _record_run(
            db,
            document,
            status="indexed",
            started=started,
            parsed=parsed,
            lab_rows=len(rows),
            avg_confidence=avg_confidence,
        )
        db.commit()
        logger.info(
            "ingest done doc=%s pages=%s chunks=%s labs=%s",
            document.id,
            parsed.page_count,
            chunk_count,
            len(rows),
        )
        return document
    except Exception as exc:  # noqa: BLE001 — 解析失败必须落状态，不能让文档卡在 parsed
        db.rollback()
        logger.exception("ingest failed doc=%s", document.id)
        document = db.get(Document, document.id) or document
        document.status = "failed"
        document.error_code = type(exc).__name__[:40]
        _record_run(
            db,
            document,
            status="failed",
            started=started,
            parsed=parsed,
            error_code=document.error_code,
        )
        db.commit()
        return document
