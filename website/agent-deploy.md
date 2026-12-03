# hotpot 健康家 · Agent 本地部署指南

这是给自动化 agent 的部署说明。目标是在一台本地机器上启动 hotpot 健康家，完成健康检查，然后把初始化交给用户。

不要把真实家庭数据、报告、邮箱或密钥写进日志、提交或回复。测试导入请使用脱敏或合成文档。

## 0. 先选部署路径

| 目标 | 使用路径 | 能力边界 |
| --- | --- | --- |
| 最快跑通、验收核心档案能力 | Docker Compose | 包含数据库、API、Web；结构化指标、OCR、字面检索可用 |
| 需要完整问答、语义检索、重排 | 本机开发模式 + Ollama + rerank | 需要 Python、Node、模型权重和更多内存 |

Docker Compose 没有内置 Ollama 和 rerank 服务。容器内的 API 默认连接 `127.0.0.1:11434`，这个地址在容器里指向容器自身，因此生成和语义检索会降级。这不是部署失败。需要完整模型能力时走第 5 节。

## 1. 前置检查

```bash
git --version
docker --version
docker compose version
curl --version
openssl version
```

Docker 路径建议至少 8GB 内存、10GB 可用磁盘。完整模型路径建议 16GB 以上内存；Ollama 的 14B 模型、嵌入模型和 rerank 权重会占数 GB。

只有本机开发模式还需要：

```bash
python3.12 --version
node --version    # 20+
npm --version
```

如果 `python3.12` 不存在，先安装 Python 3.12，或在 `make` 命令中显式传入 `PYTHON=python3.12`。

## 2. 获取代码

```bash
git clone https://github.com/Dada-liu/hotpot-health-family.git
cd hotpot-health-family
git rev-parse --short HEAD
```

如果目录已经存在，不要删除用户的 `.env`、`data/` 或数据库卷。先确认工作区状态，再执行：

```bash
git pull --ff-only
```

## 3. 生成配置

只创建缺失的 `.env`，不要覆盖已有配置：

```bash
test -f .env || cp .env.example .env
```

检查密钥。示例值只用于占位，不能用于实际部署：

```bash
grep '^FHK_SECRET_KEY=' .env
```

如果仍是 `change-me-to-a-32-byte-random-string`，生成并写入一个新密钥：

```bash
SECRET="$(openssl rand -hex 32)"
sed -i.bak "s|^FHK_SECRET_KEY=.*|FHK_SECRET_KEY=${SECRET}|" .env
rm -f .env.bak
```

要求：

- `FHK_SECRET_KEY` 至少 32 个字符。
- 保持 `FHK_BIND=127.0.0.1`，不要把服务直接绑到公网。
- 保持 `FHK_ALLOW_EXTERNAL=false`，除非用户明确要求接入外部模型。
- 不要把 `.env` 提交到 Git，也不要在回复中打印密钥。

## 4. 路径 A：Docker Compose（推荐先跑通）

在仓库根目录执行：

```bash
docker compose up -d --build
docker compose ps
```

Compose 会启动：

- `db`：PostgreSQL + pgvector，映射到 `127.0.0.1:55432`
- `api`：FastAPI，映射到 `127.0.0.1:8000`
- `web`：Nginx 托管的构建后前端，映射到 `127.0.0.1:5173`

API 容器启动时会自动执行 `alembic upgrade head`，不需要再单独执行 `make migrate`。

等待并验证：

```bash
for i in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8000/healthz >/dev/null; then break; fi
  sleep 2
done

curl -fsS http://127.0.0.1:8000/healthz
curl -fsS -o /dev/null -w 'web=%{http_code}\n' http://127.0.0.1:5173/
curl -fsS http://127.0.0.1:8000/api/openapi.json \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["info"]["title"])'
```

期望结果：

- `/healthz` 返回 `status=ok` 且 `db=ok`
- `web=200`
- API 标题为 `hotpot 健康家 API`
- `docker compose ps` 中 `db` 为 healthy，`api` 和 `web` 为 running

如果要看启动失败原因：

```bash
docker compose logs --tail=120 api
docker compose logs --tail=120 web
```

### Docker 路径的已知边界

Compose 没有 `ollama` 或 `rerank` 服务，所以：

- 导入、OCR、指标结构化、字面检索和模板问答仍可用。
- 语义召回、LLM 叙述问答可能返回 `degraded=true`。
- rerank 默认开启，但 Compose 没有启动 rerank；容器内请求不到 `127.0.0.1:8082`，可能等待超时后回退。只验收核心档案能力时可以接受；不能接受时改用本机开发路径，并在那里按第 5.4 节关闭 rerank。
- 不要为了“修好”降级而把 Ollama 端口暴露到公网，也不要把 `FHK_BIND` 改成 `0.0.0.0`。

需要完整模型能力时，使用下面的本机开发路径。

## 5. 路径 B：本机开发 + 完整模型（可选）

### 5.1 安装后端和数据库

```bash
make env
make venv
make db-up
make migrate
```

`make db-up` 只启动 PostgreSQL；`make migrate` 必须指向同一个数据库。默认端口是 `127.0.0.1:55432`。

### 5.2 启动 API 和前端

终端 1：

```bash
make dev
```

终端 2：

```bash
cd frontend
npm install
npm run dev
```

默认地址：

- Web：`http://127.0.0.1:5173`
- API：`http://127.0.0.1:8000`
- API 文档：`http://127.0.0.1:8000/api/docs`

Vite 已配置 `/api` 和 `/healthz` 代理到 `127.0.0.1:8000`，不需要额外设置前端 API 地址。

### 5.3 启动 Ollama（生成与嵌入）

```bash
ollama serve
ollama pull qwen3-embedding:0.6b
ollama pull qwen2.5:14b-instruct-q4_K_M
curl -fsS http://127.0.0.1:11434/api/tags
```

模型名要和 `.env` 中的 `FHK_EMBED_MODEL`、`FHK_LLM_MODEL` 一致。模型缺失时，结构化指标仍然可用，语义/生成相关能力会降级。

### 5.4 启动 rerank（可选）

重排服务与 API 共用根目录 `.venv`，首次安装和下载权重体积较大：

```bash
.venv/bin/pip install -r models/rerank/requirements.txt
make rerank
```

首次加载会下载 `bge-reranker-v2-m3`。如果不启动 rerank，请在 `.env` 中设置：

```bash
FHK_RERANK_ENABLED=false
```

否则每次检索可能等待重排超时后再回退。设置后重启 API。

### 5.5 完整路径验证

```bash
curl -fsS http://127.0.0.1:8000/healthz
curl -fsS -o /dev/null -w 'web=%{http_code}\n' http://127.0.0.1:5173/
```

## 6. 首次初始化

打开 `http://127.0.0.1:5173`。第一次进入是初始化页，需要创建家庭和 owner 账号。

- 不要使用真实家庭成员信息做演示。
- 不要把 owner 口令写进日志或提交。
- 初始化完成后进入家庭成员页，侧栏应显示 `hotpot 健康家`。
- 导入功能只在用户明确要求时测试，优先使用合成 PDF/图片。

## 7. 重启、日志与停止

Docker 路径：

```bash
docker compose restart api web
docker compose logs -f --tail=100 api
docker compose down
```

`docker compose down` 保留 `pgdata` 卷和 `data/`。不要执行 `docker compose down -v`，除非用户明确要求删除数据库；该操作不可恢复。

本机开发路径：

```bash
make db-down       # 停止数据库，保留数据
```

API 和 Vite 用各自终端的 `Ctrl-C` 停止。不要删除 `.env`、`data/` 或 `.venv` 来“清理”部署。

## 8. 故障排查

| 现象 | 处理 |
| --- | --- |
| 启动时报 `FHK_SECRET_KEY` 长度错误 | 用 `openssl rand -hex 32` 重新生成，至少 32 字符 |
| API 反复重启 | 先看 `docker compose logs api`；确认 `db` 已 healthy，端口 55432 未被占用 |
| `relation ... does not exist` | 迁移没跑：Compose 路径检查 API 启动日志；本机路径执行 `make migrate` |
| Web 打不开 | 检查 `docker compose ps`、`curl 127.0.0.1:5173`、容器日志 |
| 前端登录请求失败 | 确认 API 在 `127.0.0.1:8000`，Vite 代理未被改掉 |
| Ollama 连接失败 | `ollama serve` 是否运行、模型是否 pull、`.env` 模型名是否一致；不要改公网地址 |
| 首次 OCR 很慢 | RapidOCR 首次加载模型会比后续慢；等待并查看 API 日志 |
| 端口冲突 | 用 `lsof -nP -iTCP:8000 -sTCP:LISTEN` 等定位；不要直接杀未知进程，先确认归属 |

## 9. 交付给用户时必须说明

- 实际访问地址和启动方式（Docker 或本机开发）。
- `git rev-parse --short HEAD` 的提交号。
- `/healthz` 是否返回 `db=ok`。
- 是否启用 Ollama/rerank；如果未启用，明确说明哪些能力会降级。
- 数据目录是 `./data/`，数据库卷是 Compose 的 `pgdata`。
- 不要展示密钥、真实报告内容或任何家庭成员隐私。

## 10. Agent 操作底线

- 只操作当前项目目录，不修改用户其他项目。
- 不覆盖已有 `.env`，不删除 `data/`、`pgdata`、`.venv` 或用户文件。
- 不把服务绑定到 `0.0.0.0`，不关闭鉴权，不把数据库端口暴露到公网。
- 不使用真实患者数据；所有测试材料必须脱敏或合成。
- 不把“本地优先”宣传成“绝对安全”；部署说明只描述实际配置。
- 医疗边界不变：产品解释文档，不诊断、不开处方、不调整剂量。
