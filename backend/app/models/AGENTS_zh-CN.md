# app/models

本地模型客户端层。业务代码（ingest / retrieve / qa）只从这里拿模型能力，不直接写 httpx 调 Ollama，也不直接 import transformers。

- `ollama.py`：Ollama HTTP 客户端——`embed()` 批量向量（`/api/embed`），`chat()` 对话生成（`/api/chat`）。M3 向量检索与 LLM 生成共用。
- `rerank.py`：重排服务客户端（POST /rerank），超时与不可用时返回 None，调用方退回融合分。
- `ocr.py`：RapidOCR 封装（onnxruntime 本地推理），逐页图片出文本 + 行框。

## 约定

- 业务代码经 `get_client_for(cfg)` / `get_reranker_for(cfg)` 拿客户端，`cfg` 是来自 `app/settings` 的家庭 `EffectiveConfig`；客户端按 `(household_id, revision)` 缓存，保存配置后关旧换新。`get_client()` / `get_reranker()` 留给 env 默认场景（评测脚本）。本目录不读环境变量。
- 所有客户端失败返回 `None` 或抛 `ModelUnavailable`，绝不把模型故障变成 500；降级语义由调用方决定（docs/05 的降级矩阵）。
- 客户端只做协议与重试，不做业务判断（不决定 top-k、不改写文本）。
- 重排模型权重只在独立进程加载（models/rerank 服务，ADR-10）；API 进程不加载 torch 权重。

## 状态

M3 接入：embed（qwen3-embedding:0.6b）、llm（qwen2.5:14b-instruct-q4_K_M）走 Ollama；rerank（Qwen3-Reranker-0.6B）走本地独立服务；ocr（RapidOCR / PP-OCR）进程内 onnxruntime。
