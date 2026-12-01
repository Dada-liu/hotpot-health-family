# AGENTS.md（中文备份）— core

- 只有 `config.py` 读环境变量；新增配置要同时改字段、默认值、校验、`.env.example` 和 `docs/10` 的配置表。
- 日志禁止出现密钥、请求体、成员数据；JSON 格式是为了可被采集解析。
- `AppError` 的 code 是接口契约，新增要登记到 `docs/06` 第 4.4 节。
- 安全原语（口令哈希、CSRF 比较）必须用常量时间比较，不要自己造密码学。
- 中间件顺序：RequestId 最外层 → CSRF → Session；调整顺序必须补测试。
