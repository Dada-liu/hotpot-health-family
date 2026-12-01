# AGENTS.md（中文备份）— app 包

依赖单向：`api -> core, store`，`core -> 无`，`store -> core（仅配置）`。

- M1 之前不要提前建 `ingest/`、`retrieve/`、`qa/`、`schedule/`；建的时候先写 README/AGENTS 再写代码。
- `main.py` 只做组装：中间件顺序、路由、异常处理器，不写业务逻辑。
- 横切逻辑进 `core/`（中间件或依赖），不要在多个路由里复制。
