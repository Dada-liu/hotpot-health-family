# AGENTS.md（中文备份）— infra

- 干净仓库 + 填好 `.env` 后 `make up` 必须能起；改 compose 前先按这个标准验证。
- 镜像固定 tag（postgres 16、node 22、nginx 1.27），不用 `latest`。
- compose 与 Dockerfile 里不写密钥，一律从 `.env` 读。
- 对外端口绑 `127.0.0.1`；要暴露必须先上 TLS 与访问令牌（docs/09）。
- API 镜像保持非 root，`/data` 是唯一可写挂载点。
