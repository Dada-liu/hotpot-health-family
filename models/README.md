# models/

模型服务的家。M3 实况与 M0 计划不同，以本节为准：

| 能力 | M3 实现 | 说明 |
| --- | --- | --- |
| 嵌入 | Ollama `qwen3-embedding:0.6b`（`/api/embed`，1024 维） | 客户端在 `backend/app/models/ollama.py`；不占本目录 |
| 重排 | `models/rerank/`（`make rerank`，bge-reranker-v2-m3，CrossEncoder） | 独立进程，POST /rerank；选型与加载坑见该目录 README |
| 生成 | Ollama `qwen2.5:14b-instruct-q4_K_M`（`/api/chat`） | 客户端同 ollama.py；可降级为模板摘录 |
| OCR | 进程内 RapidOCR（onnxruntime） | 客户端在 `backend/app/models/ocr.py`；渲染→识别→行聚类在 ingest 流水线 |

为什么不把重排权重放进 API 进程：torch 权重 2GB+，加载会拖慢启动、吃内存、无法独立重启（ADR-10）；embed/生成本来就在 Ollama 独立进程；OCR 与 pymupdf 同为解析类库，进程内可接受。

M0 计划中的 `embed/`、`ocr/` 独立服务目录不再创建：嵌入与生成已由 Ollama 承担，OCR 以库形式接入。
