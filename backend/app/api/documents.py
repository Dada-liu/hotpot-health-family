"""文档：上传、筛选列表、详情、原文、逐项确认、回收站。"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.api.deps import can_access_member, current_user
from app.api.schemas import (
    DocumentDetailOut,
    DocumentListOut,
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
from app.jobs.handlers import run_job
from app.jobs.queue import enqueue
from app.store.models import AppUser, Chunk, Document, DocumentPage, LabResult, Member
from app.store.purge import purge_document

router = APIRouter(prefix="/documents", tags=["documents"])

TRASH_DAYS = 7
DOC_TYPES = {
    "exam_report",
    "lab_report",
    "outpatient_note",
    "discharge_summary",
    "imaging_report",
    "prescription",
    "billing",
    "invoice",
    "vaccine",
    "other",
}


def _get_document(
    db: Session, user: AppUser, document_id: str, *, include_deleted: bool = False
) -> Document:
    document = db.get(Document, document_id)
    if document is None or (document.deleted_at is not None and not include_deleted):
        raise AppError("not_found", "文档不存在", status_code=404)
    member = db.get(Member, document.member_id)
    if member is None or not can_access_member(db, user, member):
        raise AppError("not_found", "文档不存在", status_code=404)
    return document


def purge_expired_trash(db: Session, household_id: str) -> int:
    """彻底清理超过 7 天的回收站文档；请求内触发，不依赖常驻任务。"""
    cutoff = datetime.now(UTC) - timedelta(days=TRASH_DAYS)
    expired = list(
        db.scalars(
            select(Document).where(
                Document.household_id == household_id,
                Document.deleted_at.is_not(None),
                Document.deleted_at < cutoff,
            )
        )
    )
    for document in expired:
        purge_document(db, document)
    if expired:
        db.commit()
    return len(expired)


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


@router.get("", response_model=DocumentListOut)
def list_documents(
    member_id: str | None = None,
    doc_type: str | None = None,
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = None,
    q: str | None = None,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> DocumentListOut:
    purge_expired_trash(db, user.household_id)
    conditions = [
        Document.household_id == user.household_id,
        Document.deleted_at.is_(None),
    ]
    if member_id:
        member = db.get(Member, member_id)
        if member is None or not can_access_member(db, user, member):
            raise AppError("not_found", "成员不存在", status_code=404)
        conditions.append(Document.member_id == member_id)
    elif user.role == "member":
        conditions.append(Document.member_id == user.member_id)

    if doc_type:
        if doc_type not in DOC_TYPES:
            raise AppError("invalid_argument", "不支持的文件类型筛选", status_code=400)
        conditions.append(Document.doc_type == doc_type)
    for raw, op in ((from_, "ge"), (to, "le")):
        if not raw:
            continue
        try:
            parsed = datetime.strptime(raw, "%Y-%m-%d").date()
        except ValueError as exc:
            raise AppError("invalid_argument", "日期格式应为 YYYY-MM-DD", status_code=400) from exc
        conditions.append(
            Document.doc_date >= parsed if op == "ge" else Document.doc_date <= parsed
        )
    if q:
        keyword = f"%{q.strip()}%"
        if keyword != "%%":
            conditions.append(
                or_(
                    Document.org.ilike(keyword),
                    Document.id.in_(
                        select(Chunk.document_id).where(Chunk.text.ilike(keyword))
                    ),
                )
            )

    total = db.scalar(select(func.count()).select_from(Document).where(*conditions)) or 0
    stmt = (
        select(Document)
        .where(*conditions)
        .order_by(Document.doc_date.desc().nullslast(), Document.created_at.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    items = [DocumentOut.model_validate(item) for item in db.scalars(stmt)]
    return DocumentListOut(items=items, total=total, page=page, size=size)


@router.get("/trash", response_model=list[DocumentOut])
def list_trash(
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> list[DocumentOut]:
    """回收站：只列本家庭、仍在 7 天保留期内的文档。"""
    purge_expired_trash(db, user.household_id)
    conditions = [
        Document.household_id == user.household_id,
        Document.deleted_at.is_not(None),
    ]
    if user.role == "member":
        conditions.append(Document.member_id == user.member_id)
    stmt = (
        select(Document)
        .where(*conditions)
        .order_by(Document.deleted_at.desc())
        .limit(100)
    )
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

    purge_expired_trash(db, user.household_id)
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

    job = enqueue(
        db,
        household_id=user.household_id,
        kind="ingest",
        payload={"document_id": document.id},
        dedupe_key=f"ingest:{document.id}",
    )
    if settings.job_mode == "inline":
        job.status = "running"
        job.locked_at = datetime.now(UTC)
        job.attempts += 1
        db.commit()
        run_job(db, job)
        db.refresh(document)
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
    response.status_code = 201 if settings.job_mode == "inline" else 202
    return DocumentUploadOut(
        document_id=document.id,
        status=document.status,
        duplicate=False,
        document=DocumentOut.model_validate(document),
        job_id=job.id,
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
    """校正或处置单条指标：接受、修改后接受、忽略、恢复待确认。"""
    if user.role == "viewer":
        raise AppError("forbidden_role", "只读协作者不能修改识别结果", status_code=403)
    document = _get_document(db, user, document_id)
    result = db.get(LabResult, result_id)
    if result is None or result.document_id != document_id:
        raise AppError("not_found", "指标记录不存在", status_code=404)

    data = payload.model_dump(exclude_unset=True)
    decision = data.pop("review_status", None)
    if data and result.original_value is None:
        # 只留第一次人工修改前的值，便于统计"哪类模板最容易错"。
        result.original_value = {
            key: getattr(result, key)
            for key in ("analyte_name", "value_text", "unit", "ref_low", "ref_high", "flag")
        }
    for key, value in data.items():
        setattr(result, key, value)
    if "value_text" in data:
        result.value_num = _to_number(str(data["value_text"]))
    if data and "flag" not in data:
        if result.value_num is None or result.ref_low is None or result.ref_high is None:
            # 区间或数值缺失时不能保留旧判定（产品红线，docs/04 第 6.1 节）。
            result.flag = "unknown"
        elif result.value_num > result.ref_high:
            result.flag = "high"
        elif result.value_num < result.ref_low:
            result.flag = "low"
        else:
            result.flag = "normal"
        # 人工改过即视为已接受，避免"改了但仍是待确认"的悬空状态。
        decision = decision or "confirmed"

    if decision == "confirmed":
        result.review_status = "confirmed"
        result.confirmed_by = user.id
        result.confirmed_at = datetime.now(UTC)
    elif decision == "rejected":
        result.review_status = "rejected"
        result.confirmed_by = user.id
        result.confirmed_at = datetime.now(UTC)
    elif decision == "pending":
        result.review_status = "pending"
        result.confirmed_by = None
        result.confirmed_at = None

    _refresh_document_review(db, document)
    record(
        db,
        action="review.confirm" if decision == "confirmed" else "review.update",
        household_id=user.household_id,
        actor_id=user.id,
        target_type="lab_result",
        target_id=result.id,
        detail={
            "document_id": document_id,
            "fields": sorted(data.keys()),
            "decision": decision,
        },
        request=request,
    )
    db.commit()
    return LabResultOut.model_validate(result)


def _refresh_document_review(db: Session, document: Document) -> None:
    counts = dict(
        db.execute(
            select(LabResult.review_status, func.count())
            .where(LabResult.document_id == document.id)
            .group_by(LabResult.review_status)
        ).all()
    )
    if counts.get("pending"):
        document.review_status = "pending"
    elif counts:
        document.review_status = "confirmed"
    else:
        document.review_status = "none"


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
        .values(
            review_status="confirmed",
            confirmed_by=user.id,
            confirmed_at=datetime.now(UTC),
        )
    )
    _refresh_document_review(db, document)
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
    """软删除进回收站：7 天内可恢复，到期后由请求触发的清理彻底删除。"""
    if user.role == "viewer":
        raise AppError("forbidden_role", "只读协作者不能删除文档", status_code=403)
    document = _get_document(db, user, document_id)
    document.deleted_at = datetime.now(UTC)
    record(
        db,
        action="document.delete",
        household_id=user.household_id,
        actor_id=user.id,
        target_type="document",
        target_id=document.id,
        detail={
            "member_id": document.member_id,
            "page_count": document.page_count,
            "retention_days": TRASH_DAYS,
        },
        request=request,
    )
    db.commit()
    return Response(status_code=204)


@router.post("/{document_id}/restore", response_model=DocumentDetailOut)
def restore_document(
    document_id: str,
    request: Request,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> DocumentDetailOut:
    if user.role == "viewer":
        raise AppError("forbidden_role", "只读协作者不能恢复文档", status_code=403)
    document = _get_document(db, user, document_id, include_deleted=True)
    if document.deleted_at is None:
        raise AppError("state_conflict", "这份文档不在回收站", status_code=409)
    document.deleted_at = None
    record(
        db,
        action="document.restore",
        household_id=user.household_id,
        actor_id=user.id,
        target_type="document",
        target_id=document.id,
        detail={"member_id": document.member_id},
        request=request,
    )
    db.commit()
    return get_document(document_id, db, user)


@router.delete("/{document_id}/purge", status_code=204)
def purge_trash_document(
    document_id: str,
    request: Request,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> Response:
    """回收站里的立即彻底删除；不可恢复。"""
    if user.role == "viewer":
        raise AppError("forbidden_role", "只读协作者不能删除文档", status_code=403)
    document = _get_document(db, user, document_id, include_deleted=True)
    if document.deleted_at is None:
        raise AppError("state_conflict", "请先删除，再从回收站彻底删除", status_code=409)
    record(
        db,
        action="document.purge",
        household_id=user.household_id,
        actor_id=user.id,
        target_type="document",
        target_id=document.id,
        detail={"member_id": document.member_id},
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
