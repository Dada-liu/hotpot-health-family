"""删除文档/成员时的派生数据与文件清理。

数据库外键负责页面、块、索引和指标行；这里额外负责磁盘文件，
并保证旧的软删除记录也会被清理，避免“界面删了但数据还在”。
"""

from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.store.models import AppUser, Document, Member, Reminder

logger = logging.getLogger(__name__)


def _safe_unlink(path: Path, root: Path) -> None:
    try:
        target = path.resolve()
        if not target.is_relative_to(root):
            logger.warning("refuse to delete file outside data dir: %s", target)
            return
        target.unlink(missing_ok=True)
    except OSError:
        logger.warning("failed to delete file: %s", path, exc_info=True)


def _purge_files(db: Session, document: Document) -> None:
    data_dir = get_settings().data_dir.resolve()
    # 同一份原件可能被回收站里的旧文档和重新上传的新文档共用（按 sha256 存），
    # 只有确认没有别的文档引用时才删文件。
    others = db.scalar(
        select(func.count())
        .select_from(Document)
        .where(Document.file_path == document.file_path, Document.id != document.id)
    )
    if not others:
        _safe_unlink(Path(document.file_path), data_dir)
    for preview in (data_dir / "preview").glob(f"{document.id}-*.png"):
        _safe_unlink(preview, data_dir)


def purge_document(db: Session, document: Document) -> None:
    """删除文档及其页面/块/索引/指标；数据库级联外键负责子表。

    派生提醒也要真删（AGENTS 删除硬规则、docs/01 验收第 10 条）：文档没了，
    提醒引用的原文与页码也就不存在了。用户自己建的提醒（source_document_id 为空）
    不受影响。
    """
    _purge_files(db, document)
    derived = list(db.scalars(select(Reminder).where(Reminder.source_document_id == document.id)))
    for reminder in derived:
        db.delete(reminder)
    db.delete(document)


def purge_member(db: Session, member: Member) -> None:
    """删除成员前先清掉其全部文档、提醒和关联登录账号。"""
    documents = list(db.scalars(select(Document).where(Document.member_id == member.id)))
    for document in documents:
        purge_document(db, document)

    reminders = list(db.scalars(select(Reminder).where(Reminder.member_id == member.id)))
    for reminder in reminders:
        db.delete(reminder)

    db.execute(
        update(AppUser)
        .where(AppUser.household_id == member.household_id, AppUser.member_id == member.id)
        .values(status="disabled")
    )
    db.delete(member)
