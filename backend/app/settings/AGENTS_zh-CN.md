# AGENTS.md — app/settings（中文镜像）

家庭级模型与检索配置。契约见 `docs/06` 第 2.7、4.2.3 节；降级与重建语义见 `docs/05` 第 10.4、12 节。

- `schema.py` 管形状与边界。`dim` 与 `engine` 保持 `Literal` 只读；放宽它们是 schema 变更，不是配置变更。
- `base_url` 字段必须过 `is_private_url`，除非开启 `FHK_ALLOW_EXTERNAL`。永不存明文密钥；将来加 `api_key` 必须用 `secret_key` 加密，GET 只暴露 `has_key`。
- `load_config` 绝不向请求抛异常：任何失败回退 env 默认，让问答与导入降级而不是 500。
- `save_config` 只存与 env 默认的差集；相同配置不 bump `revision`；`revision` 过期返回 409。
- 客户端按 `(household_id, revision)` 缓存在 `app/models/`；revision 变化关旧换新。不要再加第二层缓存。
- 重建状态按设计放进程内存（单进程部署）；要上 worker 得先把状态挪进 `job` 表。
- 每加字段需要：schema 默认值、（仅当属于 env 时）`.env` 映射、`docs/06` 4.2.3 表格加一行、一条测试。
