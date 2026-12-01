# backend/app/core/

基础设施，不含业务：

| 文件 | 内容 |
| --- | --- |
| `config.py` | `Settings`（`FHK_` 前缀），唯一读环境变量处；密钥长度校验 |
| `logging.py` | JSON 日志 + `request_id` 上下文 |
| `errors.py` | `AppError` 与三个异常处理器 |
| `security.py` | argon2id、CSRF 令牌、口令规则 |
| `middleware.py` | `RequestIdMiddleware`、`CsrfMiddleware` |
| `ids.py` | ULID 与带前缀 ID（`mem_`、`usr_`、`hh_`） |
| `db.py` | 引擎与会话工厂 |

配置项清单见 `docs/10` 第 7 节；新增配置必须同时更新 `.env.example` 与文档。
