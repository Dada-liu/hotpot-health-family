"""把一份 PDF 从 uploaded 推到 indexed。同步执行，调用方负责事务边界。"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.core.ids import new_id
from app.ingest.analyte import AnalyteDict, extract_rows
from app.ingest.chunker import build_chunks
from app.ingest.pdf import ParsedPage, cjk_ratio, classify, find_date, find_org, parse_pdf
from app.models.ollama import ModelUnavailable, get_client
from app.store.models import Block, Chunk, ChunkParent, Document, DocumentPage, LabResult

logger = logging.getLogger(__name__)

PARSER = "pymupdf"
PARSER_VERSION = "1.28"
EMBED_BATCH = 32


def ingest_document(db: Session, document: Document, data: bytes) -> Document:
    try:
        parsed = parse_pdf(data)
        document.parser = PARSER
        document.parser_version = PARSER_VERSION
        document.page_count = parsed.page_count

        if parsed.char_count < 80 or cjk_ratio(parsed.text) < 0.15:
            document.status = "needs_review"
            document.error_code = "need_ocr"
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
                    route="text",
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
            embedder = get_client()
            for start in range(0, len(pending_chunks), EMBED_BATCH):
                batch = pending_chunks[start : start + EMBED_BATCH]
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
        db.commit()
        return document
