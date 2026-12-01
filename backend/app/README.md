# backend/app/

应用代码根。三个包，职责互斥：

| 包 | 职责 | 不该做的事 |
| --- | --- | --- |
| `api/` | 路由、入参出参、鉴权依赖 | 不写业务算法，不直接拼 SQL |
| `core/` | 配置、日志、错误、安全、中间件、ID | 不 import api / store |
| `store/` | ORM 模型、迁移 | 不含业务判断 |

`main.py` 组装应用：中间件顺序 `RequestId → CSRF → Session`，`/api` 前缀挂业务路由，`/healthz` 不鉴权。

M1 会新增 `ingest/`、`retrieve/`、`qa/`、`schedule/`、`worker/`，届时各自带 README 与 AGENTS。
