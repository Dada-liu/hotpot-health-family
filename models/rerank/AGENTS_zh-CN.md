# models/rerank

重排服务。把"召回的 20-30 条候选"按与问题的相关度重排序，低于阈值丢弃，top 8 进答案。

- 模型：`BAAI/bge-reranker-v2-m3`（568M，多语言，sentence-transformers CrossEncoder 加载，首次下载约 2.2GB）。
- 接口：`POST /rerank`，body `{"query": str, "passages": [str, ...≤50]}` → `{"results": [{"index": 0, "score": 0.9}], "model": ...}`。分数为 sigmoid 相关度，门控用 `min_rerank_score`（search.py 实测校准为 0.05，见 docs/05 第 4.3 节 M3 注记）。
- 运行：`make rerank`（与 API 同一个 `.venv`，ADR-10：权重只在本进程加载，API 进程零 torch 依赖）。
- 超时契约：调用方（backend `app/models/rerank.py`）超时 5s；服务不可用即退回 RRF 融合原序，`degraded=true`。
- 模型文件：默认从仓库根 `data/models/models/BAAI--bge-reranker-v2-m3` 找本地缓存；没有则按模型名走 HuggingFace（网络受限时先 `HF_ENDPOINT=https://hf-mirror.com HF_HUB_DISABLE_XET=1` 下载）。本仓库 hf-mirror 对该模型的 Xet 后端超时，改用 ModelScope：`snapshot_download('BAAI/bge-reranker-v2-m3', cache_dir='data/models')`。

## 为什么不是 Qwen3-Reranker-0.6B

Qwen3-Reranker-0.6B 先被选为主候选，实测后否决（数据见 docs/05 第 4.3 节 M3 注记）：

1. **打分口径不符**：该模型的打分头是 sentence-transformers 的 LogitScore 模块（last-token logits 取 true/false 分），输出无界；FlagEmbedding 的 `FlagReranker` 会按 `score.weight` 头加载、找不到就随机初始化（打分失去意义）；transformers v5 的 Qwen3 modeling 重命名有同样静默初始化问题。
2. **校准不过**：即使正确加载，对整页 chunk 的打分 gold 相关 -3.9 ~ +4.8、档案不存在内容 -5 ~ -9，sigmoid 后与 0.20 阈值组合会误杀全部改写问法（"血脂高不高"0.019）。
3. bge-reranker-v2-m3 原生 sigmoid，gold ≥ 0.084、不存在内容 ≤ 0.024，分离干净。

## 文件

- `server.py`：FastAPI + CrossEncoder，启动时加载权重并预热一次。
- `requirements.txt`：sentence-transformers / torch / transformers（<5）及体积与版本坑说明。
