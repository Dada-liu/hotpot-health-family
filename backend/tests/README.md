# backend/tests/

```
tests/
├── conftest.py      真 PG 夹具（FHK_TEST_DB_URL）、CSRF 辅助、member 账号夹具
├── unit/            ID、口令、CSRF、入参校验
└── integration/     认证闭环、成员 CRUD、越权隔离
```

运行前先 `make db-up`；`FHK_TEST_DB_URL` 缺失或库不可达时集成测试自动 skip，不会误报失败。

测试库会在 session 开始时 drop/create 表，每个用例前 truncate，互不影响。
