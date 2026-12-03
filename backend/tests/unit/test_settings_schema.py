"""设置 schema 与合并逻辑单元测试：URL 边界、差集合并、非法字段。"""

from __future__ import annotations

import pytest

from app.core.errors import AppError
from app.settings.schema import HouseholdConfig, external_url_fields, is_private_url
from app.settings.service import _diff_from_defaults, _merge, default_config, validate_payload


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:11434",
        "http://localhost:8082",
        "http://[::1]:11434",
        "http://10.0.0.5:11434",
        "http://172.16.3.4:8082",
        "http://192.168.1.20:11434",
    ],
)
def test_private_urls_allowed(url: str) -> None:
    assert is_private_url(url) is True


@pytest.mark.parametrize(
    "url",
    [
        "https://api.openai.com",
        "http://8.8.8.8:11434",
        "http://172.15.0.1:11434",  # 紧邻 172.16/12 之外
        "http://ollama:11434",  # 非 IP 主机名一律按外部处理
        "not-a-url",
    ],
)
def test_external_urls_rejected(url: str) -> None:
    assert is_private_url(url) is False


def test_external_url_fields_lists_offenders() -> None:
    config = HouseholdConfig()
    config.llm.base_url = "https://api.openai.com"
    assert external_url_fields(config) == ["llm.base_url"]
    assert external_url_fields(HouseholdConfig()) == []


def test_merge_marks_sources() -> None:
    defaults = default_config()
    merged, sources = _merge(defaults, {"llm": {"temperature": 0.7}})
    assert merged.llm.temperature == 0.7
    assert sources["llm.temperature"] == "db"
    assert sources["llm.model"] == "default"
    assert sources["embed.base_url"] == "default"


def test_merge_rejects_unknown_keys() -> None:
    with pytest.raises(Exception):  # noqa: B017 — pydantic ValidationError
        _merge(default_config(), {"llm": {"nope": 1}})


def test_diff_roundtrip() -> None:
    defaults = default_config()
    config = defaults.model_copy(deep=True)
    config.rerank.top_n = 3
    diff = _diff_from_defaults(config, defaults)
    assert diff == {"rerank": {"top_n": 3}}
    assert _diff_from_defaults(defaults, defaults) == {}


def test_validate_payload_rejects_bad_values() -> None:
    with pytest.raises(AppError) as err:
        validate_payload({"llm": {"temperature": 1.5}})
    assert err.value.code == "invalid_argument"
    assert err.value.status_code == 400

    with pytest.raises(AppError):
        validate_payload({"embed": {"dim": 512}})  # 只读维度

    with pytest.raises(AppError):
        validate_payload({"ocr": {"engine": "tesseract"}})  # 只读引擎

    with pytest.raises(AppError):
        validate_payload({"unknown_section": {}})


def test_validate_payload_accepts_full_default() -> None:
    config = validate_payload(default_config().model_dump())
    assert config.embed.dim == 1024
    assert config.ocr.engine == "rapidocr"
