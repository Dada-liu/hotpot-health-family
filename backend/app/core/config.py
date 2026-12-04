"""应用配置。唯一读取环境变量的地方（pydantic-settings）。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FHK_",
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = "dev"
    secret_key: str
    db_url: str = "postgresql+psycopg://fhk:fhk@127.0.0.1:55432/fhk"
    test_db_url: str | None = None
    data_dir: Path = Path("./data")
    bind: str = "127.0.0.1"
    timezone: str = "Asia/Shanghai"
    log_level: str = "INFO"
    session_max_age: int = 1800
    allow_external: bool = False
    max_upload_mb: int = 25
    max_upload_pages: int = 300
    version: str = "0.1.0"

    # ---- M6 任务队列 ----
    # inline：上传请求内跑完（单机默认，行为与 M5 一致）；worker：只入队，由 worker 进程处理。
    job_mode: Literal["inline", "worker"] = "inline"
    job_poll_interval: float = 2.0
    job_max_attempts: int = 3

    # ---- M3 模型位（默认值对准本机 Ollama，见 docs/05 降级矩阵）----
    ollama_url: str = "http://127.0.0.1:11434"
    embed_model: str = "qwen3-embedding:0.6b"
    embed_timeout: float = 15.0
    llm_model: str = "qwen2.5:14b-instruct-q4_K_M"
    llm_timeout: float = 30.0
    rerank_url: str = "http://127.0.0.1:8082"
    rerank_timeout: float = 10.0
    rerank_enabled: bool = True

    @field_validator("secret_key")
    @classmethod
    def _secret_strong_enough(cls, value: str) -> str:
        if len(value) < 32:
            raise ValueError("FHK_SECRET_KEY 至少 32 个字符；请用 openssl rand -hex 32 生成")
        return value

    @field_validator("log_level")
    @classmethod
    def _log_level(cls, value: str) -> str:
        value = value.upper()
        if value not in {"DEBUG", "INFO", "WARNING", "ERROR"}:
            raise ValueError("FHK_LOG_LEVEL 只能是 DEBUG/INFO/WARNING/ERROR")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
