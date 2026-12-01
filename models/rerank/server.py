"""Qwen3-Reranker-0.6B 重排服务。启动加载权重 + 预热，POST /rerank 打分。

运行：FHK_RERANK_MODEL 可换模型（换模型 = 换打分口径，需在 docs/05 记录并重测）。
加载器用 sentence-transformers 的 CrossEncoder：该模型的打分头是 ST 的
LogitScore 模块（对 last-token logits 取 true/false 分），FlagEmbedding 的
FlagReranker 会把它当成 score.weight 头随机初始化（打分失去意义），实测见
docs/05 第 4.3 节 M3 注记。
"""

from __future__ import annotations

import logging
import os
import time
from contextlib import asynccontextmanager

import torch
import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

MODEL_NAME = os.environ.get("FHK_RERANK_MODEL", "BAAI/bge-reranker-v2-m3")
MAX_PAIRS = 50

ranker = None  # CrossEncoder，lifespan 中初始化


def _resolve_model_path(name: str) -> str:
    """优先用本地下载（modelscope 缓存，见 README），没有再走 HuggingFace 名。

    缓存按仓库根定位：data/models/models/<org>--<model>/snapshots/<rev>。
    """
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]  # server.py -> rerank/ -> models/ -> 仓库根
    slug = name.replace("/", "--")
    candidates = sorted((root / "data" / "models" / "models" / slug / "snapshots").glob("*"))
    if candidates:
        return str(candidates[-1])
    return name


def _load_ranker():
    """优先 MPS（Apple Silicon），失败退回 CPU。0.5B 模型 CPU 也够快。"""
    from sentence_transformers import CrossEncoder

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    loaded = CrossEncoder(
        _resolve_model_path(MODEL_NAME),
        device=device,
        model_kwargs={"dtype": torch.float32},
    )
    logger.info("reranker loaded device=%s model=%s", device, MODEL_NAME)
    return loaded


def _warmup() -> None:
    started = time.perf_counter()
    ranker.predict([["warmup", "预热"]], show_progress_bar=False)
    logger.info("reranker warmup done in %.0fms", (time.perf_counter() - started) * 1000)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global ranker
    ranker = _load_ranker()
    _warmup()
    yield
    del ranker


app = FastAPI(title="fhk-rerank", lifespan=lifespan)


class RerankIn(BaseModel):
    query: str = Field(min_length=1)
    passages: list[str] = Field(min_length=1, max_length=MAX_PAIRS)


class RerankOut(BaseModel):
    results: list[dict]
    model: str


@app.post("/rerank", response_model=RerankOut)
def rerank(payload: RerankIn) -> RerankOut:
    if ranker is None:
        raise HTTPException(status_code=503, detail="model not loaded")
    pairs = [[payload.query, passage] for passage in payload.passages]
    started = time.perf_counter()
    scores = ranker.predict(pairs, show_progress_bar=False)
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    logger.info("rerank pairs=%s ms=%s", len(pairs), elapsed_ms)
    results = [
        {"index": index, "score": round(float(score), 4)}
        for index, score in enumerate(scores.tolist())
    ]
    return RerankOut(results=results, model=MODEL_NAME)


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok" if ranker is not None else "loading", "model": MODEL_NAME}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8082)
