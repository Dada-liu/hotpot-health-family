"""模型客户端层。业务代码从这里取 embed / rerank / llm / ocr 能力。"""

from __future__ import annotations

from app.models.ollama import ChatMessage, ModelUnavailable, OllamaClient, get_client, reset_client

__all__ = [
    "ChatMessage",
    "ModelUnavailable",
    "OllamaClient",
    "get_client",
    "reset_client",
]
