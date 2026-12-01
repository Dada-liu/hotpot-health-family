# infra/

部署与数据库初始化。

| 路径 | 用途 |
| --- | --- |
| `postgres/init.sql` | 建 `fhk_test`、`vector` 扩展；`pg_jieba` 存在时建 `fhk_zh` 分词配置 |
| `postgres/Dockerfile` | 可选：在 pgvector 上编译 pg_jieba（M1 中文全文检索需要） |
| `docker/api.Dockerfile` | API 镜像（非 root，`/data` 挂载） |
| `docker/web.Dockerfile` | 前端构建 + nginx |
| `nginx/default.conf` | 静态托管，`/api` 反代到 api:8000，SSE 不缓冲 |

M0 默认用官方 `pgvector/pgvector:pg16`；需要中文分词时把 compose 的 db 改成 `build: {dockerfile: infra/postgres/Dockerfile}`。
