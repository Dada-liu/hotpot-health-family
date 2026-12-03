"""重排服务客户端。失败返回 None，调用方退回融合原序（docs/05 降级矩阵）。"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import httpx

if TYPE_CHECKING:
    from app.settings.service import EffectiveConfig

logger = logging.getLogger(__name__)


@dataclass
class RerankClient:
    base_url: str
    timeout: float = 5.0
    _client: httpx.Client = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._client = httpx.Client(base_url=self.base_url, timeout=None)

    def score(self, query: str, passages: list[str]) -> list[float] | None:
        """返回与 passages 等长的分数；服务不可达/超时返回 None。"""
        if not passages:
            return []
        try:
            response = self._client.post(
                "/rerank",
                json={"query": query, "passages": passages},
                timeout=self.timeout,
            )
            response.raise_for_status()
            results = response.json()["results"]
            by_index = {item["index"]: float(item["score"]) for item in results}
            return [by_index.get(i, 0.0) for i in range(len(passages))]
        except Exception as exc:  # noqa: BLE001 — 任何故障都按"退回融合分"处理
            logger.warning("rerank unavailable err=%s", type(exc).__name__)
            return None

    def healthy(self) -> bool:
        try:
            return self._client.get("/healthz", timeout=2.0).status_code == 200
        except Exception:  # noqa: BLE001
            return False

    def close(self) -> None:
        self._client.close()


def get_reranker_for(cfg: EffectiveConfig) -> RerankClient:
    """按 (household_id, revision) 缓存；revision 变化后旧客户端关闭替换。"""
    key = (cfg.household_id, cfg.revision)
    client = _clients.get(key)
    if client is None:
        for stale_key in [k for k in _clients if k[0] == cfg.household_id]:
            _clients.pop(stale_key).close()
        client = RerankClient(
            base_url=cfg.values.rerank.base_url, timeout=cfg.values.rerank.timeout_s
        )
        _clients[key] = client
    return client


_clients: dict[tuple[str, int], RerankClient] = {}


_client: RerankClient | None = None


def get_reranker() -> RerankClient:
    """env 默认单例（评测脚本等无家庭上下文场景）。"""
    global _client
    if _client is None:
        from app.core.config import get_settings

        cfg = get_settings()
        _client = RerankClient(base_url=cfg.rerank_url, timeout=cfg.rerank_timeout)
    return _client


def reset_reranker() -> None:
    global _client
    if _client is not None:
        _client.close()
    _client = None
    for client in _clients.values():
        client.close()
    _clients.clear()
