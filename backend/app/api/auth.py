"""认证：首次初始化、登录、登出、当前用户。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.api.schemas import AuthOut, BootstrapIn, LoginIn, UserOut
from app.core.audit import record
from app.core.config import get_settings
from app.core.db import get_session
from app.core.errors import AppError
from app.core.ids import new_id
from app.core.security import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    hash_password,
    new_csrf_token,
    password_problem,
    verify_password,
)
from app.store.models import AppUser, Household

router = APIRouter(prefix="/auth", tags=["auth"])

LOCK_AFTER_FAILURES = 5
LOCK_MINUTES = 10


def _issue_session(request: Request, response: Response, user: AppUser) -> str:
    request.session.clear()
    request.session["uid"] = user.id
    request.session["hh"] = user.household_id
    request.session["epoch"] = user.session_epoch
    csrf_token = new_csrf_token()
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token,
        max_age=get_settings().session_max_age,
        httponly=False,
        samesite="lax",
        secure=False,
    )
    return csrf_token


@router.post("/bootstrap", response_model=AuthOut, status_code=201)
def bootstrap(
    payload: BootstrapIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_session),
) -> AuthOut:
    """仅在系统没有任何用户时可用；创建家庭与 owner。"""
    existing = db.scalar(select(func.count()).select_from(AppUser))
    if existing:
        raise AppError("already_initialized", "系统已初始化，请直接登录", status_code=409)

    problem = password_problem(payload.password)
    if problem:
        raise AppError("weak_password", problem, status_code=400)

    household = Household(
        id=new_id("hh"), name=payload.household_name.strip(), timezone=payload.timezone
    )
    user = AppUser(
        id=new_id("usr"),
        household_id=household.id,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role="owner",
    )
    db.add(household)
    db.flush()  # 先落 household，满足 app_user 的外键
    db.add(user)
    record(
        db,
        action="auth.bootstrap",
        household_id=household.id,
        actor_id=user.id,
        target_type="household",
        target_id=household.id,
        detail={"role": "owner"},
        request=request,
    )
    db.commit()

    csrf_token = _issue_session(request, response, user)
    return AuthOut(user=UserOut.model_validate(user), csrf_token=csrf_token)


@router.post("/login", response_model=AuthOut)
def login(
    payload: LoginIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_session),
) -> AuthOut:
    user = db.scalar(select(AppUser).where(AppUser.email == payload.email))
    now = datetime.now(UTC)

    if user is not None and user.locked_until and user.locked_until > now:
        retry_after = int((user.locked_until - now).total_seconds()) + 1
        raise AppError(
            "account_locked",
            f"尝试次数过多，请 {retry_after // 60 + 1} 分钟后再试",
            status_code=429,
            details={"retry_after_seconds": retry_after},
        )

    if user is None or not verify_password(user.password_hash, payload.password):
        if user is not None:
            user.failed_attempts += 1
            if user.failed_attempts >= LOCK_AFTER_FAILURES:
                user.locked_until = now + timedelta(minutes=LOCK_MINUTES)
                user.failed_attempts = 0
            record(
                db,
                action="auth.failed",
                household_id=user.household_id,
                actor_id=user.id,
                target_type="app_user",
                target_id=user.id,
                detail={"reason": "bad_password"},
                request=request,
            )
            db.commit()
        else:
            record(
                db,
                action="auth.failed",
                target_type="app_user",
                detail={"reason": "unknown_user"},
                request=request,
            )
            db.commit()
        raise AppError("invalid_credentials", "邮箱或口令不正确", status_code=401)

    if user.status != "active":
        raise AppError("account_disabled", "该账号已停用", status_code=403)

    user.failed_attempts = 0
    user.locked_until = None
    record(
        db,
        action="auth.login",
        household_id=user.household_id,
        actor_id=user.id,
        target_type="app_user",
        target_id=user.id,
        detail={"role": user.role},
        request=request,
    )
    db.commit()

    csrf_token = _issue_session(request, response, user)
    return AuthOut(user=UserOut.model_validate(user), csrf_token=csrf_token)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response) -> Response:
    request.session.clear()
    response.delete_cookie(SESSION_COOKIE)
    response.delete_cookie(CSRF_COOKIE)
    return Response(status_code=204)


@router.post("/logout-all", status_code=204)
def logout_all(
    request: Request,
    response: Response,
    db: Session = Depends(get_session),
    user: AppUser = Depends(current_user),
) -> Response:
    """吊销该账号在所有设备上的会话：纪元 +1，旧 Cookie 立即失效。"""
    user.session_epoch += 1
    record(
        db,
        action="auth.logout_all",
        household_id=user.household_id,
        actor_id=user.id,
        target_type="app_user",
        target_id=user.id,
        detail={"session_epoch": user.session_epoch},
        request=request,
    )
    db.commit()
    request.session.clear()
    response.delete_cookie(SESSION_COOKIE)
    response.delete_cookie(CSRF_COOKIE)
    return Response(status_code=204)


@router.get("/me", response_model=UserOut)
def me(user: AppUser = Depends(current_user)) -> UserOut:
    return UserOut.model_validate(user)
