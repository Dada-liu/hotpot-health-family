# AGENTS.md（中文备份）— models

- 每个服务都是无状态的：请求进、向量/块出，不访问数据库。
- 固定模型 revision 并在响应里返回；`chunk.model_rev` 记录它，变更即触发重建索引。
- `embed` 必须一次前向同时返回 dense 与 sparse，不要为同一段文本调两个模型。
- 批量与超时是契约：embed 32、rerank 50、rerank 超时 3s。
- 日志不出现文档正文，只记数量、耗时、模型 revision。
