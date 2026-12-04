"""Ollama 客户端：批量嵌入与对话生成。失败抛 ModelUnavailable，由调用方降级。

业务代码用 get_client_for(cfg) 按家庭配置构造，缓存键 (household_id, revision)；
配置保存后 revision 变化，旧客户端被关闭替换，下一条请求即生效。
get_client() 保留给 env 默认场景（评测脚本、降级路径）。
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import httpx

from app.core.config import Settings

if TYPE_CHECKING:
    from app.settings.service import EffectiveConfig

logger = logging.getLogger(__name__)


class ModelUnavailable(Exception):
    """模型服务不可达、超时或返回异常；调用方必须降级，不得冒泡成 500。"""


@dataclass
class ChatMessage:
    role: str
    content: str


@dataclass
class OllamaClient:
    """/api/embed 与 /api/chat 的薄封装；只做协议、重试与维度校验。

    base_url 是嵌入服务地址；llm_base_url 缺省与 base_url 相同（分节配置允许
    嵌入与生成指向不同端点）。
    """

    base_url: str
    embed_model: str
    llm_model: str
    embed_timeout: float = 15.0
    llm_timeout: float = 30.0
    temperature: float = 0.2
    llm_base_url: str | None = None
    retries: int = 2
    _client: httpx.Client = field(init=False, repr=False)
    _llm_client: httpx.Client = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._client = httpx.Client(base_url=self.base_url, timeout=None)
        if self.llm_base_url is None or self.llm_base_url == self.base_url:
            self._llm_client = self._client
        else:
            self._llm_client = httpx.Client(base_url=self.llm_base_url, timeout=None)

    @property
    def embed_model_rev(self) -> str:
        return self.embed_model

    def _post(
        self, path: str, payload: dict, timeout: float, client: httpx.Client | None = None
    ) -> dict:
        http = client or self._client
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                response = http.post(path, json=payload, timeout=timeout)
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
            "options": {"temperature": self.temperature},
        }
        data = self._post("/api/chat", payload, timeout or self.llm_timeout, self._llm_client)
        message = data.get("message") or {}
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise ModelUnavailable("chat 返回空正文")
        return content

    def chat_stream(
        self, messages: list[ChatMessage], timeout: float | None = None
    ) -> Iterator[str]:
        """流式对话，逐段返回模型输出的原始分片。

        与 chat() 用同一套提示词与 format=json 约束：调用方（qa/stream.py）负责从
        分片里解出 answer_md 并校验句柄。开始下发后不再重试——重试会把同一段正文
        吐两遍，宁可让调用方降级。
        """
        payload = {
            "model": self.llm_model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
            "format": "json",
            "options": {"temperature": self.temperature},
        }
        try:
            with self._llm_client.stream(
                "POST", "/api/chat", json=payload, timeout=timeout or self.llm_timeout
            ) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        logger.warning("ollama /api/chat stream line is not json")
                        continue
                    content = (data.get("message") or {}).get("content")
                    if isinstance(content, str) and content:
                        yield content
                    if data.get("done"):
                        break
        except ModelUnavailable:
            raise
        except Exception as exc:  # noqa: BLE001 — 任何网络/协议错误都按不可用处理
            raise ModelUnavailable(f"/api/chat 流不可用: {type(exc).__name__}") from exc

    def close(self) -> None:
        self._client.close()
        if self._llm_client is not self._client:
            self._llm_client.close()


def _build(cfg: EffectiveConfig) -> OllamaClient:
    values = cfg.values
    return OllamaClient(
        base_url=values.embed.base_url,
        embed_model=values.embed.model,
        llm_model=values.llm.model,
        embed_timeout=values.embed.timeout_s,
        llm_timeout=values.llm.timeout_s,
        temperature=values.llm.temperature,
        llm_base_url=values.llm.base_url,
    )


_clients: dict[tuple[str, int], OllamaClient] = {}


def get_client_for(cfg: EffectiveConfig) -> OllamaClient:
    """按 (household_id, revision) 缓存；revision 变化后旧客户端关闭替换。"""
    key = (cfg.household_id, cfg.revision)
    client = _clients.get(key)
    if client is None:
        for stale_key in [k for k in _clients if k[0] == cfg.household_id]:
            _clients.pop(stale_key).close()
        client = _build(cfg)
        _clients[key] = client
    return client


_client: OllamaClient | None = None


def get_client(settings: Settings | None = None) -> OllamaClient:
    """env 默认单例（评测脚本与无家庭上下文场景）；测试可用 reset_client() 重建。"""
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
    for client in _clients.values():
        client.close()
    _clients.clear()
