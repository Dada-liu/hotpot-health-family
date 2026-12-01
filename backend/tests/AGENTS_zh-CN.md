# AGENTS.md（中文备份）— tests

- 集成测试必须用真 PostgreSQL；依赖 PG 行为（JSONB、部分索引）的地方不得用 SQLite 替代。
- 除不可变数据外夹具都用 function 级；用例之间 truncate 清表。
- 断言状态码、错误 `code` 与响应形状，不断言文案。
- 禁止提交真实病历；夹具必须合成或不可逆脱敏，并在 `fixtures/README.md` 写明来源。
- 依赖时间的测试注入时钟，禁止 `sleep`。
