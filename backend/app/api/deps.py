"""请求级依赖：当前用户、角色校验、可访问成员。"""

from __future__ import annotations

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AppError
from app.store.models import AppUser, Member


def current_user(request: Request, db: Session = Depends(get_session)) -> AppUser:
    uid = request.session.get("uid")
    if not uid:
        raise AppError("unauthenticated", "请先登录", status_code=401)
    user = db.get(AppUser, uid)
    if user is None or user.status != "active":
        request.session.clear()
        raise AppError("unauthenticated", "会话已失效，请重新登录", status_code=401)
    # 登出全部会话后，旧 Cookie 的 epoch 对不上，必须重新登录。
    if request.session.get("epoch") != user.session_epoch:
        request.session.clear()
        raise AppError("unauthenticated", "会话已失效，请重新登录", status_code=401)
    return user


def require_owner(user: AppUser = Depends(current_user)) -> AppUser:
    if user.role != "owner":
        raise AppError("forbidden_role", "该操作仅家庭档案维护者可执行", status_code=403)
    return user


def can_access_member(db: Session, user: AppUser, member: Member) -> bool:
    if member.household_id != user.household_id or member.deleted_at is not None:
        return False
    if user.role in {"owner", "viewer"}:
        return True
    return user.member_id == member.id


def get_accessible_member(
    member_id: str,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> Member:
    member = db.get(Member, member_id)
    if member is None or not can_access_member(db, user, member):
        # 不区分"不存在"与"无权"，避免枚举
        raise AppError("not_found", "成员不存在", status_code=404)
    return member
