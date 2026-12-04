"""设置 API：owner 查看/修改/测试当前家庭的模型与检索参数。契约见 docs/06 第 4.2.3 节。

安全边界：全部端点 require_owner；base_url 仅允许 loopback/私网（除非
FHK_ALLOW_EXTERNAL=true）；连接失败不阻止保存，业务请求走既有降级路径。
"""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.deps import require_owner
from app.api.schemas import (
    ReindexOut,
    SectionStatusOut,
    SettingsOut,
    SettingsPutIn,
    SettingsTestIn,
    SettingsTestOut,
)
from app.core.audit import record
from app.core.config import get_settings
from app.core.db import get_session
from app.core.errors import AppError
from app.settings import reindex
from app.settings.schema import SECTIONS, external_url_fields
from app.settings.service import (
    EffectiveConfig,
    default_config,
    health_check,
    load_config,
    save_config,
    test_config,
)
from app.store.models import AppUser

router = APIRouter(prefix="/settings", tags=["settings"])


def _snapshot(db: Session, user: AppUser, cfg: EffectiveConfig | None = None) -> SettingsOut:
    cfg = cfg or load_config(db, user.household_id)
    return SettingsOut(
        revision=cfg.revision,
        updated_at=cfg.updated_at,
        updated_by=cfg.updated_by,
        allow_external=get_settings().allow_external,
        config=cfg.values,
        defaults=default_config(),
        sources=cfg.sources,
        health={name: SectionStatusOut(**asdict(res)) for name, res in health_check(cfg.values).items()},
        embed_stale_chunks=reindex.stale_chunk_count(
            db, user.household_id, cfg.values.embed.model
        ),
        reindex=ReindexOut(**asdict(reindex.get_status(user.household_id))),
    )


@router.get("/models", response_model=SettingsOut)
def get_models(
    db: Session = Depends(get_session), user: AppUser = Depends(require_owner)
) -> SettingsOut:
    return _snapshot(db, user)


@router.put("/models", response_model=SettingsOut)
def put_models(
    payload: SettingsPutIn,
    request: Request,
    db: Session = Depends(get_session),
    user: AppUser = Depends(require_owner),
) -> SettingsOut:
    old = load_config(db, user.household_id).values
    cfg = save_config(db, user.household_id, payload.config, payload.revision, user.id)
    changed = [
        section
        for section in SECTIONS
        if getattr(old, section) != getattr(cfg.values, section)
    ]
    if changed:
        record(
            db,
            action="settings.model.update",
            household_id=user.household_id,
            actor_id=user.id,
            target_type="app_setting",
            target_id=user.household_id,
            detail={"revision": cfg.revision, "sections": changed},
            request=request,
        )
        db.commit()
    return _snapshot(db, user, cfg)


@router.post("/models/test", response_model=SettingsTestOut)
def test_models(
    payload: SettingsTestIn,
    db: Session = Depends(get_session),
    user: AppUser = Depends(require_owner),
) -> SettingsTestOut:
    values = payload.config or load_config(db, user.household_id).values
    if not get_settings().allow_external:
        offenders = external_url_fields(values)
        if offenders:
            raise AppError(
                "external_url_forbidden",
                "默认不允许连接公网模型端点：" + "、".join(offenders),
                status_code=400,
            )
    results = test_config(values, payload.sections)
    return SettingsTestOut(
        results={name: SectionStatusOut(**asdict(res)) for name, res in results.items()}
    )


@router.post("/models/reindex", response_model=ReindexOut, status_code=status.HTTP_202_ACCEPTED)
def start_reindex(
    db: Session = Depends(get_session), user: AppUser = Depends(require_owner)
) -> ReindexOut:
    del db
    return ReindexOut(**asdict(reindex.start(user.household_id)))


@router.get("/models/reindex", response_model=ReindexOut)
def reindex_status(
    db: Session = Depends(get_session), user: AppUser = Depends(require_owner)
) -> ReindexOut:
    del db
    return ReindexOut(**asdict(reindex.get_status(user.household_id)))
