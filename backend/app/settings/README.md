# app/settings

家庭级模型与检索配置：owner 在设置页维护，落 `app_setting` 表，保存后下一条请求生效。

- `schema.py`：五组配置（embed / rerank / llm / ocr / retrieval）的 Pydantic 形状与取值边界；`base_url` 私网校验（loopback/私网放行，其余需 `FHK_ALLOW_EXTERNAL`）；`dim`/`engine` 用 Literal 锁成只读。
- `service.py`：`load_config`（env 默认 + DB 差集合并，逐字段标注 db/default 来源，异常回退纯默认）、`save_config`（差集落库、同配置不 bump、revision 乐观锁 409）、`test_config`（分组并发连接测试）、`health_check`（轻量探测，单项 ≤2s）。
- `reindex.py`：嵌入模型更换后的向量重建。内存状态机（idle/running/done/failed + total/done），后台线程分批重嵌并更新 `chunk.model_rev`；同一家庭同时只允许一个任务。

配置消费方：`qa/service.py`、`retrieve/search.py`、`qa/generate.py`、`ingest/pipeline.py` 经 `load_config` 取当前家庭配置；模型客户端按 `(household_id, revision)` 缓存（见 `app/models/`）。

契约：表结构见 `docs/06` 第 2.7 节，接口见第 4.2.3 节，降级与重建语义见 `docs/05` 第 10.4、12 节。
