"""Ollama 客户端：批量嵌入与对话生成。失败抛 ModelUnavailable，由调用方降级。"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)


class ModelUnavailable(Exception):
    """模型服务不可达、超时或返回异常；调用方必须降级，不得冒泡成 500。"""


@dataclass
class ChatMessage:
    role: str
    content: str


@dataclass
class OllamaClient:
    """/api/embed 与 /api/chat 的薄封装；只做协议、重试与维度校验。"""

    base_url: str
    embed_model: str
    llm_model: str
    embed_timeout: float = 15.0
    llm_timeout: float = 30.0
    retries: int = 2
    _client: httpx.Client = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._client = httpx.Client(base_url=self.base_url, timeout=None)

    @property
    def embed_model_rev(self) -> str:
        return self.embed_model

    def _post(self, path: str, payload: dict, timeout: float) -> dict:
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                response = self._client.post(path, json=payload, timeout=timeout)
                response.raise_for_status()
                return response.json()
            except Exception as exc:  # noqa: BLE001 — 任何网络/协议错误都按不可用处理
                last_error = exc
                logger.warning("ollama %s attempt=%s err=%s", path, attempt, type(exc).__name__)
        raise ModelUnavailable(f"{path} 不可达: {type(last_error).__name__}")

    def embed(self, texts: list[str], dims: int | None = None) -> list[list[float]]:
        """批量嵌入；返回与输入等长的向量。dims 用于校验模型维度是否对得上表结构。"""
        if not texts:
            return []
        payload: dict = {"model": self.embed_model, "input": texts}
        if dims:
            payload["dimensions"] = dims
        data = self._post("/api/embed", payload, self.embed_timeout)
        embeddings = data.get("embeddings")
        if not isinstance(embeddings, list) or len(embeddings) != len(texts):
            raise ModelUnavailable("embed 返回数量与输入不一致")
        vectors: list[list[float]] = []
        for item in embeddings:
            if not isinstance(item, list):
                raise ModelUnavailable("embed 返回非向量")
            vectors.append([float(v) for v in item])
        return vectors

    def chat(self, messages: list[ChatMessage], timeout: float | None = None) -> str:
        """非流式对话，返回完整正文。温度压低，证据约束类任务不需要发散。"""
        payload = {
            "model": self.llm_model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.2},
        }
        data = self._post("/api/chat", payload, timeout or self.llm_timeout)
        message = data.get("message") or {}
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise ModelUnavailable("chat 返回空正文")
        return content

    def close(self) -> None:
        self._client.close()


_client: OllamaClient | None = None


def get_client(settings: Settings | None = None) -> OllamaClient:
    """进程内单例；测试可通过 reset_client() 清掉后重建。"""
    global _client
    if _client is None:
        cfg = settings
        if cfg is None:
            from app.core.config import get_settings

            cfg = get_settings()
        _client = OllamaClient(
            base_url=cfg.ollama_url,
            embed_model=cfg.embed_model,
            llm_model=cfg.llm_model,
            embed_timeout=cfg.embed_timeout,
            llm_timeout=cfg.llm_timeout,
        )
    return _client


def reset_client() -> None:
    global _client
    if _client is not None:
        _client.close()
    _client = None
