# models/

模型服务的家。M0 为空目录（只有文档），M1 起放三个独立服务，各自 Dockerfile：

| 服务 | 接口 | 模型 |
| --- | --- | --- |
| `embed/` | `POST /embed` → `{dense[1024], sparse{token_id:weight}}` | bge-m3（FP16，批量 ≤32） |
| `rerank/` | `POST /rerank` → `[{index, score}]` | bge-reranker-v2-m3（一次 ≤50 对，超时 3s） |
| `ocr/` | `POST /parse` → `blocks[]` | PaddleOCR-VL（版面 + VLM 两阶段） |

为什么不放进 API 进程：权重各约 2.3GB，加载会拖慢启动、吃内存、无法独立扩缩（ADR-10）。契约见 `docs/03` 第 2 节、`docs/04` 第 5.2 节的 `Block` 结构。
