"""家庭级模型与检索配置的强类型 schema。语义与默认值见 docs/06 第 4.2.3 节。

env 默认值 → DB 差集覆盖 的合并逻辑在 service.py；本文件只做形状与取值校验。
"""

from __future__ import annotations

import ipaddress
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field

EMBED_DIM = 1024  # 与 chunk.dense vector(1024) 对齐；换维度必须走迁移，第一版只读
OCR_ENGINE = "rapidocr"  # 第一版不做引擎切换，只读展示

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"


class EmbedConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_url: str = DEFAULT_OLLAMA_URL
    model: str = "qwen3-embedding:0.6b"
    timeout_s: float = Field(default=15.0, gt=0, le=120)
    batch_size: int = Field(default=32, ge=1, le=256)
    dim: Literal[1024] = 1024  # 只读：与库表 vector(1024) 对齐


class RerankConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    base_url: str = "http://127.0.0.1:8082"
    model: str = "BAAI/bge-reranker-v2-m3"  # 展示用；服务端模型不由此处热切换
    timeout_s: float = Field(default=5.0, gt=0, le=60)
    top_n: int = Field(default=8, ge=1, le=30)  # 进答案的条数
    candidate_k: int = Field(default=30, ge=1, le=100)  # 送重排的候选数


class LlmConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_url: str = DEFAULT_OLLAMA_URL
    model: str = "qwen2.5:14b-instruct-q4_K_M"
    temperature: float = Field(default=0.2, ge=0, le=1)
    timeout_s: float = Field(default=30.0, gt=0, le=300)


class OcrConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    min_text_chars: int = Field(default=80, ge=0, le=2000)  # 文本层低于此值才走 OCR
    dpi: int = Field(default=300, ge=100, le=600)
    engine: Literal["rapidocr"] = "rapidocr"  # 只读：第一版不做引擎切换


class RetrievalConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dense_k: int = Field(default=40, ge=1, le=200)
    lexical_k: int = Field(default=20, ge=1, le=100)
    rrf_k: int = Field(default=60, ge=1, le=200)
    final_k: int = Field(default=8, ge=1, le=50)


class HouseholdConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    embed: EmbedConfig = Field(default_factory=EmbedConfig)
    rerank: RerankConfig = Field(default_factory=RerankConfig)
    llm: LlmConfig = Field(default_factory=LlmConfig)
    ocr: OcrConfig = Field(default_factory=OcrConfig)
    retrieval: RetrievalConfig = Field(default_factory=RetrievalConfig)


SECTIONS = ("embed", "rerank", "llm", "ocr", "retrieval")

_PRIVATE_NETS = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
)


def is_private_url(url: str) -> bool:
    """只允许 loopback / 私网端点；非 IP 主机名一律视为外部（docs/09 隐私边界）。"""
    host = urlsplit(url).hostname
    if not host:
        return False
    if host == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    if ip.is_loopback:
        return True
    return any(ip in net for net in _PRIVATE_NETS)


def external_url_fields(config: HouseholdConfig) -> list[str]:
    """返回指向公网的 base_url 字段名（embed/rerank/llm）。"""
    offenders: list[str] = []
    for section in ("embed", "rerank", "llm"):
        url = getattr(config, section).base_url
        if not is_private_url(url):
            offenders.append(f"{section}.base_url")
    return offenders
