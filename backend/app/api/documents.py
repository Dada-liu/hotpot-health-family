"""文档：上传、列表、详情、原文、指标确认、删除。"""

from __future__ import annotations

import hashlib
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.deps import can_access_member, current_user
from app.api.schemas import (
    DocumentDetailOut,
    DocumentOut,
    DocumentUploadOut,
    LabResultOut,
    LabResultPatch,
    PageOut,
)
from app.core.audit import record
from app.core.config import get_settings
from app.core.db import get_session
from app.core.errors import AppError
from app.core.ids import new_id
from app.ingest.image import IMAGE_KINDS, images_to_pdf, sniff_kind
from app.ingest.pipeline import ingest_document
from app.store.models import AppUser, Document, DocumentPage, LabResult, Member
from app.store.purge import purge_document

router = APIRouter(prefix="/documents", tags=["documents"])


def _get_document(db: Session, user: AppUser, document_id: str) -> Document:
    document = db.get(Document, document_id)
    if document is None or document.deleted_at is not None:
        raise AppError("not_found", "文档不存在", status_code=404)
    member = db.get(Member, document.member_id)
    if member is None or not can_access_member(db, user, member):
        raise AppError("not_found", "文档不存在", status_code=404)
    return document


def _storage_path(household_id: str, sha256: str, suffix: str) -> Path:
    base = get_settings().data_dir / "files" / household_id / sha256[:2]
    return base / f"{sha256}{suffix}"


def _pdf_page_count(pdf_bytes: bytes) -> int:
    import pymupdf

    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
            return pdf.page_count
    except Exception as exc:  # noqa: BLE001
        raise AppError("unsupported_media", "PDF 无法读取", status_code=415) from exc


@router.get("", response_model=list[DocumentOut])
def list_documents(
    member_id: str | None = None,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> list[DocumentOut]:
    stmt = select(Document).where(
        Document.household_id == user.household_id, Document.deleted_at.is_(None)
    )
    if member_id:
        member = db.get(Member, member_id)
        if member is None or not can_access_member(db, user, member):
            raise AppError("not_found", "成员不存在", status_code=404)
        stmt = stmt.where(Document.member_id == member_id)
    elif user.role == "member":
        stmt = stmt.where(Document.member_id == user.member_id)
    stmt = stmt.order_by(Document.doc_date.desc().nullslast(), Document.created_at.desc())
    return [DocumentOut.model_validate(item) for item in db.scalars(stmt)]


@router.post("", response_model=DocumentUploadOut)
async def upload_document(
    request: Request,
    response: Response,
    member_id: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> DocumentUploadOut:
    if user.role == "viewer":
        raise AppError("forbidden_role", "只读协作者不能导入文档", status_code=403)

    member = db.get(Member, member_id)
    if member is None or not can_access_member(db, user, member):
        raise AppError("not_found", "成员不存在", status_code=404)

    content = await file.read()
    limit = get_settings().max_upload_mb * 1024 * 1024
    if not content:
        raise AppError("invalid_argument", "文件为空", status_code=400)
    if len(content) > limit:
        raise AppError(
            "file_too_large", f"文件超过 {get_settings().max_upload_mb}MB", status_code=413
        )

    # 按 magic bytes 判型，扩展名交叉校验；content-type 仅作参考（HEIC 常是 octet-stream）
    kind = sniff_kind(content)
    ext = Path(file.filename or "").suffix.lower()
    if kind == "pdf":
        if ext != ".pdf":
            raise AppError("unsupported_media", "扩展名与文件内容不符", status_code=415)
        pdf_bytes = content
    elif kind in IMAGE_KINDS:
        allowed_ext, label = IMAGE_KINDS[kind]
        if ext not in allowed_ext:
            raise AppError(
                "unsupported_media",
                f"扩展名与文件内容不符：内容看起来是 {label} 图片",
                status_code=415,
            )
        pdf_bytes = images_to_pdf(content, kind)
    else:
        raise AppError(
            "unsupported_media",
            "只支持 PDF 或 JPG、PNG、WebP、BMP、TIFF、HEIC 图片",
            status_code=415,
        )

    settings = get_settings()
    if _pdf_page_count(pdf_bytes) > settings.max_upload_pages:
        raise AppError(
            "file_too_large",
            f"文件超过 {settings.max_upload_pages} 页",
            status_code=413,
        )

    # 重复检测用原始上传内容的 sha256；落库的是（转换后的）PDF
    sha256 = hashlib.sha256(content).hexdigest()
    existing = db.scalar(
        select(Document).where(
            Document.household_id == user.household_id,
            Document.sha256 == sha256,
            Document.deleted_at.is_(None),
        )
    )
    if existing is not None:
        response.status_code = 200
        return DocumentUploadOut(
            document_id=existing.id,
            status=existing.status,
            duplicate=True,
            document=DocumentOut.model_validate(existing),
        )

    path = _storage_path(user.household_id, sha256, ".pdf")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pdf_bytes)

    document = Document(
        id=new_id("doc"),
        household_id=user.household_id,
        member_id=member.id,
        doc_type="other",
        status="uploaded",
        review_status="none",
        sha256=sha256,
        mime="application/pdf",
        file_path=str(path),
        file_size=len(pdf_bytes),
        uploaded_by=user.id,
    )
    db.add(document)
    db.commit()

    document = ingest_document(db, document, pdf_bytes)
    record(
        db,
        action="document.upload",
        household_id=user.household_id,
        actor_id=user.id,
        target_type="document",
        target_id=document.id,
        detail={
            "member_id": member.id,
            "status": document.status,
            "file_size": document.file_size,
            "page_count": document.page_count,
        },
        request=request,
    )
    db.commit()
    response.status_code = 201
    return DocumentUploadOut(
        document_id=document.id,
        status=document.status,
        duplicate=False,
        document=DocumentOut.model_validate(document),
    )


@router.get("/{document_id}", response_model=DocumentDetailOut)
def get_document(
    document_id: str,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> DocumentDetailOut:
    document = _get_document(db, user, document_id)
    pages = list(
        db.scalars(
            select(DocumentPage)
            .where(DocumentPage.document_id == document.id)
            .order_by(DocumentPage.page_no)
        )
    )
    results = list(
        db.scalars(
            select(LabResult)
            .where(LabResult.document_id == document.id)
            .order_by(LabResult.page_no, LabResult.created_at)
        )
    )
    pending = sum(1 for item in results if item.review_status == "pending")
    return DocumentDetailOut(
        document=DocumentOut.model_validate(document),
        pages=[PageOut.model_validate(item) for item in pages],
        results=[LabResultOut.model_validate(item) for item in results],
        pending_count=pending,
    )


@router.get("/{document_id}/pages/{page_no}.png")
def get_page_image(
    document_id: str,
    page_no: int,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> FileResponse:
    """把原 PDF 的某一页渲染成 PNG，前端只做图片与 bbox 叠加。"""
    import pymupdf

    document = _get_document(db, user, document_id)
    source = Path(document.file_path)
    if not source.exists():
        raise AppError("not_found", "原文文件已不存在", status_code=404)

    cache = get_settings().data_dir / "preview" / f"{document.id}-{page_no}.png"
    if not cache.exists():
        try:
            with pymupdf.open(source) as pdf:
                if page_no < 1 or page_no > pdf.page_count:
                    raise AppError("not_found", "页码超出范围", status_code=404)
                pixmap = pdf[page_no - 1].get_pixmap(matrix=pymupdf.Matrix(2, 2))
                cache.parent.mkdir(parents=True, exist_ok=True)
                pixmap.save(cache)
        except AppError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise AppError("parse_failed", "这一页渲染失败了", status_code=500) from exc

    return FileResponse(
        cache,
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.get("/{document_id}/file")
def get_document_file(
    document_id: str,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> FileResponse:
    document = _get_document(db, user, document_id)
    path = Path(document.file_path)
    if not path.exists():
        raise AppError("not_found", "原文文件已不存在", status_code=404)
    return FileResponse(path, media_type="application/pdf", filename=f"{document.id}.pdf")


@router.patch("/{document_id}/results/{result_id}", response_model=LabResultOut)
def patch_result(
    document_id: str,
    result_id: str,
    payload: LabResultPatch,
    request: Request,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> LabResultOut:
    if user.role == "viewer":
        raise AppError("forbidden_role", "只读协作者不能修改识别结果", status_code=403)
    _get_document(db, user, document_id)
    result = db.get(LabResult, result_id)
    if result is None or result.document_id != document_id:
        raise AppError("not_found", "指标记录不存在", status_code=404)

    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(result, key, value)
    if "value_text" in data:
        result.value_num = _to_number(str(data["value_text"]))
    if result.value_num is None or result.ref_low is None or result.ref_high is None:
        # 区间或数值缺失时不能保留旧判定（产品红线，docs/04 第 6.1 节）。
        result.flag = "unknown"
    elif result.value_num > result.ref_high:
        result.flag = "high"
    elif result.value_num < result.ref_low:
        result.flag = "low"
    else:
        result.flag = "normal"
    record(
        db,
        action="review.confirm",
        household_id=user.household_id,
        actor_id=user.id,
        target_type="lab_result",
        target_id=result.id,
        detail={"document_id": document_id, "fields": sorted(data.keys())},
        request=request,
    )
    db.commit()
    return LabResultOut.model_validate(result)


@router.post("/{document_id}/confirm", response_model=DocumentDetailOut)
def confirm_document(
    document_id: str,
    request: Request,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> DocumentDetailOut:
    if user.role == "viewer":
        raise AppError("forbidden_role", "只读协作者不能确认数据", status_code=403)
    document = _get_document(db, user, document_id)
    pending = db.scalar(
        select(func.count())
        .select_from(LabResult)
        .where(LabResult.document_id == document.id, LabResult.review_status == "pending")
    )
    db.execute(
        update(LabResult)
        .where(LabResult.document_id == document.id, LabResult.review_status == "pending")
        .values(review_status="confirmed")
    )
    document.review_status = "confirmed"
    record(
        db,
        action="review.confirm",
        household_id=user.household_id,
        actor_id=user.id,
        target_type="document",
        target_id=document.id,
        detail={"confirmed_pending": pending or 0},
        request=request,
    )
    db.commit()
    return get_document(document_id, db, user)


@router.delete("/{document_id}", status_code=204)
def delete_document(
    document_id: str,
    request: Request,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> Response:
    if user.role == "viewer":
        raise AppError("forbidden_role", "只读协作者不能删除文档", status_code=403)
    document = _get_document(db, user, document_id)
    record(
        db,
        action="document.delete",
        household_id=user.household_id,
        actor_id=user.id,
        target_type="document",
        target_id=document.id,
        detail={"member_id": document.member_id, "page_count": document.page_count},
        request=request,
    )
    purge_document(db, document)
    db.commit()
    return Response(status_code=204)


def _to_number(text: str) -> float | None:
    cleaned = text.strip().replace("，", "").replace(",", "")
    try:
        return float(cleaned)
    except ValueError:
        return None
