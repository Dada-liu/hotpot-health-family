# backend/app/api/

HTTP 契约层。当前路由：

| 前缀 | 文件 | 说明 |
| --- | --- | --- |
| `/api/auth` | `auth.py` | bootstrap（仅首次）、login（5 次失败锁 10 分钟）、logout、me |
| `/api/members` | `members.py` | 列表、新建、详情、修改、软删除（需姓名确认） |
| `/healthz` | `health.py` | 进程 + 数据库健康检查 |
| `/api/docs` | `main.py` | OpenAPI 文档（`/api/openapi.json`） |

`deps.py` 提供 `current_user`、`require_owner`、`get_accessible_member`；`schemas.py` 是入参出参契约。

权限规则在服务端强制：member 角色只能看到绑定给自己的成员，越权一律 404（不暴露存在性）。
