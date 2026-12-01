# AGENTS.md（中文备份）— api

- 新接口四件套：`schemas.py` 里的出入参、签名上的鉴权依赖、集成测试、`docs/06` 第 4 节的条目。
- 鉴权只在服务端做，不能只靠前端隐藏。对象级校验统一走 `deps.get_accessible_member`。
- 成员不存在与无权限都返回 `404 not_found`，不泄露存在性。
- 金额用整数分；日期用 `date`；时间戳必须带时区。
- 不允许出现第二种错误形状，统一 `AppError`。
- `/api/openapi.json` 要稳定：改字段名等于破坏前端生成类型，需要同步改前端。
