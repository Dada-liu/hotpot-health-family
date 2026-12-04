"""流式问答的首字延迟与增量下发断言。

模型被替换成"按固定节奏吐分片"的假实现：这样断言的是我们自己的流水线
（检索 → 提示词 → 增量解码 → SSE），而不是某台机器上推理快不快。
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from fastapi.testclient import TestClient

from app.models.ollama import ModelUnavailable, OllamaClient
from app.qa.service import DISCLAIMER

QUESTION = "低盐低脂饮食的建议"


def _events(body: str) -> list[tuple[str, dict[str, Any]]]:
    parsed: list[tuple[str, dict[str, Any]]] = []
    for block in body.split("\n\n"):
        event = None
        data = None
        for line in block.split("\n"):
            if line.startswith("event:"):
                event = line[len("event:") :].strip()
            elif line.startswith("data:"):
                data = line[len("data:") :].strip()
        if event and data:
            parsed.append((event, json.loads(data)))
    return parsed


def _first(events: list[tuple[str, dict[str, Any]]], name: str) -> dict[str, Any]:
    for event, data in events:
        if event == name:
            return data
    raise AssertionError(f"缺少 {name} 事件：{[item[0] for item in events]}")


def _patch_no_embed(monkeypatch: Any) -> None:
    """关掉向量召回：让检索只走字面命中，测试不依赖 Ollama。"""

    def embed(self: Any, texts: list[str], dims: int | None = None) -> list[list[float]]:
        raise ModelUnavailable("test: embed disabled")

    monkeypatch.setattr(OllamaClient, "embed", embed)


def _fake_stream(chunks: int = 40, delay: float = 0.015):
    """假模型：quote 取 S1 证据原文片段，按 chunks 段吐完整 JSON。"""

    def chat_stream(self: Any, messages: list[Any], timeout: float | None = None):
        user = messages[-1].content
        match = re.search(r'<evidence id="S1">\n\[[^\]]*\] ([^\n]{6,40})', user)
        quote = match.group(1).strip() if match else ""
        body = json.dumps(
            {"answer_md": f"档案里写着：{quote} [S1]。", "citations": [{"h": "S1", "quote": quote}]},
            ensure_ascii=False,
        )
        size = max(1, len(body) // chunks)
        for index in range(0, len(body), size):
            time.sleep(delay)
            yield body[index : index + size]

    return chat_stream


def test_stream_tokens_arrive_before_generation_completes(
    owner_client: TestClient,
    owner_member: str,
    uploaded_doc: dict,
    monkeypatch: Any,
) -> None:
    """token 必须是边生成边下发：首字远早于整段完成（假模型整段约 1.2s）。"""
    _patch_no_embed(monkeypatch)
    monkeypatch.setattr(OllamaClient, "chat_stream", _fake_stream(chunks=60, delay=0.02))

    with owner_client.stream(
        "POST",
        "/api/qa/ask/stream",
        json={"member_id": owner_member, "question": QUESTION},
    ) as response:
        assert response.status_code == 200, response.text
        body = "".join(response.iter_text())

    events = _events(body)
    names = [item[0] for item in events]
    assert names[0] == "route", names
    assert "evidence" in names
    assert names.count("token") >= 5, names
    assert "reset" not in names, "正文与校验结果一致时不该发 reset"

    done = _first(events, "done")
    assert done["first_token_ms"] > 0
    assert done["latency_ms"] > 1100, done
    # 假模型整段要 1.2s 才吐完：首字与结束之间必须留出这段生成时间，
    # 用相对差值而不是绝对毫秒，避免首题冷启动把断言打红
    assert done["latency_ms"] - done["first_token_ms"] > 800, done

    streamed = "".join(data["text"] for event, data in events if event == "token")
    authoritative = done["result"]["answer"].removesuffix(DISCLAIMER).strip()
    assert streamed.strip() == authoritative

    citations = done["result"]["citations"]
    assert citations and citations[0]["handle"] == "S1"


def test_unknown_handle_triggers_reset_to_template(
    owner_client: TestClient,
    owner_member: str,
    uploaded_doc: dict,
    monkeypatch: Any,
) -> None:
    """正文引用了证据里没有的句柄：中止生成，用 reset 覆盖已下发内容。"""
    _patch_no_embed(monkeypatch)

    def chat_stream(self: Any, messages: list[Any], timeout: float | None = None):
        body = json.dumps(
            {"answer_md": "指标都在正常范围 [S9]。", "citations": [{"h": "S9", "quote": "x"}]},
            ensure_ascii=False,
        )
        yield from body

    monkeypatch.setattr(OllamaClient, "chat_stream", chat_stream)

    with owner_client.stream(
        "POST",
        "/api/qa/ask/stream",
        json={"member_id": owner_member, "question": QUESTION},
    ) as response:
        assert response.status_code == 200, response.text
        body = "".join(response.iter_text())

    events = _events(body)
    names = [item[0] for item in events]
    assert "reset" in names, names
    done = _first(events, "done")
    assert done["degraded"] is True
    assert done["result"]["citations"], "模板兜底也要带原文引用"
    reset_text = _first(events, "reset")["text"]
    assert "S9" not in reset_text
