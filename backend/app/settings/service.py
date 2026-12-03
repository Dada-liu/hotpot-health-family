"""配置的加载、保存与分组连接测试。

合并口径：env（app/core/config.py）给出默认值，app_setting.config 只存差集；
每个字段都能标注来源（db/default），页面据此展示"当前值来自哪里"。
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import pydantic
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.ids import new_id
from app.settings.schema import (
    SECTIONS,
    EmbedConfig,
    HouseholdConfig,
    LlmConfig,
    OcrConfig,
    RerankConfig,
    RetrievalConfig,
    external_url_fields,
)
from app.store.models import AppSetting

logger = logging.getLogger(__name__)


@dataclass
class EffectiveConfig:
    """一次请求内使用的最终配置：值 + 来源 + 版本。"""

    household_id: str
    revision: int  # 0 = 无 DB 行，纯默认
    values: HouseholdConfig
    sources: dict[str, str] = field(default_factory=dict)  # "embed.model" -> "db" | "default"
    updated_at: datetime | None = None
    updated_by: str | None = None


def default_config(settings: Settings | None = None) -> HouseholdConfig:
    """env 默认：能映射到 FHK_* 字段的用 env，其余用 schema 字面默认。"""
    cfg = settings or get_settings()
    return HouseholdConfig(
        embed=EmbedConfig(base_url=cfg.ollama_url, model=cfg.embed_model, timeout_s=cfg.embed_timeout),
        rerank=RerankConfig(
            enabled=cfg.rerank_enabled, base_url=cfg.rerank_url, timeout_s=cfg.rerank_timeout
        ),
        llm=LlmConfig(base_url=cfg.ollama_url, model=cfg.llm_model, timeout_s=cfg.llm_timeout),
        ocr=OcrConfig(),
        retrieval=RetrievalConfig(),
    )


def _merge(
    defaults: HouseholdConfig, overrides: dict
) -> tuple[HouseholdConfig, dict[str, str]]:
    """defaults + 差集 → 最终值与逐字段来源。未知键/非法值由 Pydantic 拒掉。"""
    merged: dict[str, dict] = {}
    sources: dict[str, str] = {}
    base = defaults.model_dump()
    for section in SECTIONS:
        stored_section = overrides.get(section) if isinstance(overrides, dict) else None
        stored_section = stored_section if isinstance(stored_section, dict) else {}
        merged[section] = dict(base[section])
        for key, value in stored_section.items():
            merged[section][key] = value
            sources[f"{section}.{key}"] = "db"
        for key in base[section]:
            sources.setdefault(f"{section}.{key}", "default")
    return HouseholdConfig.model_validate(merged), sources


def load_config(db: Session, household_id: str) -> EffectiveConfig:
    """env 默认 + DB 覆盖。任何异常都回退纯默认，绝不让配置问题弄挂业务请求。"""
    defaults = default_config()
    try:
        row = db.scalar(select(AppSetting).where(AppSetting.household_id == household_id))
        values, sources = _merge(defaults, (row.config or {}) if row else {})
        if row is None:
            return EffectiveConfig(
                household_id=household_id, revision=0, values=values, sources=sources
            )
        return EffectiveConfig(
            household_id=household_id,
            revision=row.revision,
            values=values,
            sources=sources,
            updated_at=row.updated_at,
            updated_by=row.updated_by,
        )
    except Exception:  # noqa: BLE001 — 配置损坏时回退默认，业务降级而非 500
        logger.exception("load_config failed household=%s, fallback to defaults", household_id)
        return EffectiveConfig(household_id=household_id, revision=0, values=defaults)


def _diff_from_defaults(values: HouseholdConfig, defaults: HouseholdConfig) -> dict:
    """只存与 env 默认不同的字段，未触碰的字段跟随 env 变化。"""
    diff: dict[str, dict] = {}
    current, base = values.model_dump(), defaults.model_dump()
    for section in SECTIONS:
        section_diff = {
            key: value for key, value in current[section].items() if value != base[section][key]
        }
        if section_diff:
            diff[section] = section_diff
    return diff


def save_config(
    db: Session,
    household_id: str,
    values: HouseholdConfig,
    base_revision: int,
    user_id: str,
) -> EffectiveConfig:
    """整体保存。同配置不 bump；revision 乐观锁冲突抛 409。"""
    if not get_settings().allow_external:
        offenders = external_url_fields(values)
        if offenders:
            raise AppError(
                "external_url_forbidden",
                "默认不允许把健康档案发到公网模型端点："
                + "、".join(offenders)
                + "。确需使用请在服务端设置 FHK_ALLOW_EXTERNAL=true。",
                status_code=400,
            )

    row = db.scalar(select(AppSetting).where(AppSetting.household_id == household_id))
    current_revision = row.revision if row else 0
    if base_revision != current_revision:
        raise AppError(
            "revision_conflict",
            "配置已被其他人修改，请刷新后重试",
            status_code=409,
        )

    defaults = default_config()
    diff = _diff_from_defaults(values, defaults)
    if row is not None and (row.config or {}) == diff:
        return load_config(db, household_id)  # 相同配置不 bump
    if row is None and not diff:
        return load_config(db, household_id)  # 全默认且无行，无需落库

    if row is None:
        row = AppSetting(id=new_id("set"), household_id=household_id, config=diff, revision=1)
        db.add(row)
    else:
        row.config = diff
        row.revision = current_revision + 1
    row.updated_by = user_id
    row.updated_at = datetime.now().astimezone()
    db.commit()
    return load_config(db, household_id)


# ---------- 分组连接测试 ----------


@dataclass
class SectionResult:
    ok: bool
    latency_ms: int
    detail: str
    model: str | None = None
    dim: int | None = None


def _test_embed(cfg: EmbedConfig) -> SectionResult:
    from app.models.ollama import ModelUnavailable, OllamaClient

    client = OllamaClient(
        base_url=cfg.base_url,
        embed_model=cfg.model,
        llm_model=cfg.model,
        embed_timeout=cfg.timeout_s,
        retries=0,
    )
    started = time.perf_counter()
    try:
        vectors = client.embed(["配置连接测试"], dims=1024)
    except ModelUnavailable:
        return SectionResult(False, _elapsed(started), "嵌入服务不可达或超时")
    finally:
        client.close()
    dim = len(vectors[0]) if vectors else 0
    if dim != 1024:
        return SectionResult(
            False, _elapsed(started), f"返回维度 {dim}，与库表 vector(1024) 不一致", cfg.model, dim
        )
    return SectionResult(True, _elapsed(started), "嵌入可用，维度 1024", cfg.model, dim)


def _test_llm(cfg: LlmConfig) -> SectionResult:
    from app.models.ollama import ChatMessage, ModelUnavailable, OllamaClient

    client = OllamaClient(
        base_url=cfg.base_url,
        embed_model=cfg.model,
        llm_model=cfg.model,
        llm_timeout=cfg.timeout_s,
        temperature=cfg.temperature,
        retries=0,
    )
    started = time.perf_counter()
    try:
        client.chat(
            [ChatMessage(role="user", content='Reply with JSON only: {"ok": true}')],
            timeout=cfg.timeout_s,
        )
    except ModelUnavailable:
        return SectionResult(False, _elapsed(started), "生成服务不可达、超时或返回空")
    finally:
        client.close()
    return SectionResult(True, _elapsed(started), "生成可用", cfg.model)


def _test_rerank(cfg: RerankConfig) -> SectionResult:
    from app.models.rerank import RerankClient

    if not cfg.enabled:
        return SectionResult(True, 0, "重排已停用，保存后问答不走重排", cfg.model)
    client = RerankClient(base_url=cfg.base_url, timeout=cfg.timeout_s)
    started = time.perf_counter()
    try:
        scores = client.score("配置连接测试", ["家庭健康档案"])
    finally:
        client.close()
    if scores is None:
        return SectionResult(False, _elapsed(started), "重排服务不可达或超时")
    return SectionResult(True, _elapsed(started), "重排可用", cfg.model)


def _test_ocr(cfg: OcrConfig) -> SectionResult:
    from app.models.ocr import get_engine
    from app.models.ollama import ModelUnavailable

    if not cfg.enabled:
        return SectionResult(True, 0, "OCR 已停用，扫描页将留在待核对")
    started = time.perf_counter()
    try:
        get_engine()
    except ModelUnavailable:
        return SectionResult(False, _elapsed(started), "OCR 引擎不可用（rapidocr 未安装或初始化失败）")
    return SectionResult(True, _elapsed(started), "OCR 引擎可用（rapidocr）")


def _elapsed(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


# 各组测试函数的入参类型不同（EmbedConfig/LlmConfig/...），按键分发时统一擦成 Any
_TESTERS: dict[str, Callable[[Any], SectionResult]] = {
    "embed": _test_embed,
    "rerank": _test_rerank,
    "llm": _test_llm,
    "ocr": _test_ocr,
}


def test_config(values: HouseholdConfig, sections: list[str] | None = None) -> dict[str, SectionResult]:
    """分组并发测试；单项超时不超过该组配置的 timeout，绝不拖死请求。"""
    names = sections or ["embed", "rerank", "llm", "ocr"]
    unknown = [name for name in names if name not in _TESTERS]
    if unknown:
        raise AppError("invalid_argument", f"未知的测试分组：{'、'.join(unknown)}", status_code=400)
    futures: dict[str, Future[SectionResult]] = {}
    with ThreadPoolExecutor(max_workers=len(names)) as pool:
        for name in names:
            futures[name] = pool.submit(_TESTERS[name], getattr(values, name))
        return {name: future.result() for name, future in futures.items()}


def validate_payload(payload: dict) -> HouseholdConfig:
    """PUT 请求体 → 强类型配置；非法字段抛 400。"""
    try:
        return HouseholdConfig.model_validate(payload)
    except pydantic.ValidationError as exc:
        details = [
            {"field": ".".join(str(p) for p in err.get("loc", [])), "message": err.get("msg", "")}
            for err in exc.errors()
        ]
        raise AppError("invalid_argument", "配置参数不合法", status_code=400, details=details) from exc


# ---------- 轻量健康探测（GET 状态用，不做真实推理） ----------


def _health_ollama(base_url: str, model: str) -> SectionResult:
    import httpx

    started = time.perf_counter()
    try:
        response = httpx.get(f"{base_url.rstrip('/')}/api/tags", timeout=2.0)
        response.raise_for_status()
        names = [str(item.get("name", "")) for item in response.json().get("models", [])]
    except Exception:  # noqa: BLE001 — 探测失败只反映到状态点，不影响主流程
        return SectionResult(False, _elapsed(started), "服务不可达", model)
    installed = any(name == model or name.startswith(f"{model}:") for name in names)
    if installed:
        return SectionResult(True, _elapsed(started), "服务可达，模型已安装", model)
    return SectionResult(False, _elapsed(started), "服务可达，但模型未安装", model)


def _health_rerank(cfg: RerankConfig) -> SectionResult:
    from app.models.rerank import RerankClient

    if not cfg.enabled:
        return SectionResult(True, 0, "已停用", cfg.model)
    started = time.perf_counter()
    client = RerankClient(base_url=cfg.base_url, timeout=2.0)
    try:
        ok = client.healthy()
    finally:
        client.close()
    detail = "服务可达" if ok else "服务不可达"
    return SectionResult(ok, _elapsed(started), detail, cfg.model)


def _health_ocr(cfg: OcrConfig) -> SectionResult:
    import importlib.util

    if not cfg.enabled:
        return SectionResult(True, 0, "已停用")
    installed = importlib.util.find_spec("rapidocr") is not None
    detail = "引擎已安装（rapidocr）" if installed else "rapidocr 未安装"
    return SectionResult(installed, 0, detail)


def health_check(values: HouseholdConfig) -> dict[str, SectionResult]:
    """各服务健康状态；并发探测，单项 ≤2s，绝不让状态页被拖死。"""
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {
            "embed": pool.submit(_health_ollama, values.embed.base_url, values.embed.model),
            "rerank": pool.submit(_health_rerank, values.rerank),
            "llm": pool.submit(_health_ollama, values.llm.base_url, values.llm.model),
            "ocr": pool.submit(_health_ocr, values.ocr),
        }
        return {name: future.result() for name, future in futures.items()}
