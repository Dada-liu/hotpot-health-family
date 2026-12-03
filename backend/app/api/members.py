"""成员档案 CRUD。权限规则见 docs/09 第 4 节。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import can_access_member, current_user, get_accessible_member, require_owner
from app.api.schemas import MemberIn, MemberOut, MemberOverviewOut, MemberPatch
from app.core.audit import record
from app.core.db import get_session
from app.core.errors import AppError
from app.core.ids import new_id
from app.retrieve.overview import member_overview
from app.store.models import AppUser, Member
from app.store.purge import purge_member

router = APIRouter(prefix="/members", tags=["members"])


@router.get("", response_model=list[MemberOut])
def list_members(
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> list[MemberOut]:
    stmt = select(Member).where(
        Member.household_id == user.household_id, Member.deleted_at.is_(None)
    )
    if user.role == "member":
        stmt = stmt.where(Member.id == user.member_id)
    stmt = stmt.order_by(Member.created_at)
    return [MemberOut.model_validate(m) for m in db.scalars(stmt)]


@router.post("", response_model=MemberOut, status_code=201)
def create_member(
    payload: MemberIn,
    request: Request,
    db: Session = Depends(get_session),
    user: AppUser = Depends(require_owner),
) -> MemberOut:
    member = Member(
        id=new_id("mem"),
        household_id=user.household_id,
        name=payload.name.strip(),
        relation=payload.relation.strip(),
        sex=payload.sex,
        birth_date=payload.birth_date,
        aliases=payload.aliases,
        is_minor=payload.is_minor,
        guardian_user_id=user.id if payload.is_minor else None,
        note=payload.note,
    )
    db.add(member)
    record(
        db,
        action="member.create",
        household_id=user.household_id,
        actor_id=user.id,
        target_type="member",
        target_id=member.id,
        detail={"relation": member.relation, "is_minor": member.is_minor},
        request=request,
    )
    db.commit()
    return MemberOut.model_validate(member)


@router.get("/{member_id}", response_model=MemberOut)
def get_member(
    member: Member = Depends(get_accessible_member),
) -> MemberOut:
    return MemberOut.model_validate(member)


@router.patch("/{member_id}", response_model=MemberOut)
def update_member(
    payload: MemberPatch,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
    member: Member = Depends(get_accessible_member),
) -> MemberOut:
    if user.role == "viewer":
        raise AppError("forbidden_role", "只读协作者不能修改档案", status_code=403)
    if user.role == "member" and user.member_id != member.id:
        raise AppError("forbidden_role", "只能修改自己的档案", status_code=403)

    data = payload.model_dump(exclude_unset=True)
    if data.get("is_minor") is True and member.birth_date is None and "birth_date" not in data:
        raise AppError("invalid_argument", "未成年成员需要填写出生日期", status_code=400)
    for key, value in data.items():
        setattr(member, key, value.strip() if isinstance(value, str) else value)
    db.commit()
    return MemberOut.model_validate(member)


@router.delete("/{member_id}", status_code=204)
def delete_member(
    member_id: str,
    confirm_name: str,
    request: Request,
    db: Session = Depends(get_session),
    user: AppUser = Depends(require_owner),
) -> Response:
    member = db.get(Member, member_id)
    if member is None or not can_access_member(db, user, member):
        raise AppError("not_found", "成员不存在", status_code=404)
    if confirm_name.strip() != member.name:
        raise AppError("confirmation_mismatch", "请输入成员姓名以确认删除", status_code=400)
    record(
        db,
        action="member.delete",
        household_id=user.household_id,
        actor_id=user.id,
        target_type="member",
        target_id=member.id,
        detail={"cascade": ["documents", "reminders", "app_user"]},
        request=request,
    )
    purge_member(db, member)
    db.commit()
    return Response(status_code=204)


@router.get("/{member_id}/overview", response_model=MemberOverviewOut)
def get_member_overview(
    member: Member = Depends(get_accessible_member),
    db: Session = Depends(get_session),
) -> MemberOverviewOut:
    return MemberOverviewOut(**member_overview(db, member))
