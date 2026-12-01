# 数据模型与接口契约

状态：v0.1
上游：[03-architecture.md](03-architecture.md)、[04-document-pipeline.md](04-document-pipeline.md)、[05-retrieval-and-qa.md](05-retrieval-and-qa.md)
下游：[10-implementation.md](10-implementation.md)（迁移与实现顺序）

约定：本文的 DDL 是**契约**，实现必须与之一致；任何字段改动先改这里，再写 Alembic 迁移。

## 1. ER 概览

```
household 1─n app_user
household 1─n member
member    1─n document 1─n document_page
                      1─n block
                      1─n lab_result        ── analyte
                      1─n clinical_event
                      1─n medication
                      1─n cost_item
                      1─n invoice
                      1─n chunk_parent 1─n chunk
member    1─n reminder 1─n occurrence 1─n delivery
household 1─n conversation 1─n message 1─n message_citation
household 1─n job
household 1─n audit_log
```

设计取舍：

- **不用 PostgreSQL ENUM**，统一 `text + CHECK`。理由：加值不用 ALTER TYPE，迁移可回滚。
- **金额用整数分**（`*_cents bigint`），禁止 float/numeric 混用。
- **时间统一 `timestamptz`**；`doc_date` 用 `date`（报告日期本身没有时刻）。
- **附件不入库**，库里存 `file_path` 与 `sha256`。
- 所有业务表带 `household_id`，即使可以通过 join 推导——检索路径要能单表过滤，避免每查一次都 join。

## 2. 核心 DDL

### 2.1 家庭与成员

```sql
CREATE TABLE household (
  id            text PRIMARY KEY,              -- hh_<ulid>
  name          text NOT NULL,
  timezone      text NOT NULL DEFAULT 'Asia/Shanghai',
  created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE app_user (
  id            text PRIMARY KEY,
  household_id  text NOT NULL REFERENCES household(id) ON DELETE CASCADE,
  email         text NOT NULL,
  password_hash text NOT NULL,                -- argon2id
  role          text NOT NULL CHECK (role IN ('owner','member','viewer')),
  member_id     text,                          -- member 角色绑定的成员
  status        text NOT NULL DEFAULT 'active' CHECK (status IN ('active','disabled')),
  created_at    timestamptz NOT NULL DEFAULT now(),
  UNIQUE (household_id, email)
);

CREATE TABLE member (
  id              text PRIMARY KEY,
  household_id    text NOT NULL REFERENCES household(id) ON DELETE CASCADE,
  name            text NOT NULL,
  relation        text NOT NULL,               -- 父亲/母亲/本人/女儿 ...
  sex             text NOT NULL CHECK (sex IN ('male','female','other','unknown')),
  birth_date      date,
  aliases         jsonb NOT NULL DEFAULT '[]', -- ["我爸","老爷子"]
  is_minor        boolean NOT NULL DEFAULT false,
  guardian_user_id text REFERENCES app_user(id),
  note            text,                        -- 加密存储
  created_at      timestamptz NOT NULL DEFAULT now(),
  deleted_at      timestamptz
);
CREATE INDEX ON member (household_id) WHERE deleted_at IS NULL;
```

### 2.2 文档与页面

```sql
CREATE TABLE document (
  id               text PRIMARY KEY,
  household_id     text NOT NULL REFERENCES household(id) ON DELETE CASCADE,
  member_id        text NOT NULL REFERENCES member(id),
  doc_type         text NOT NULL CHECK (doc_type IN (
                     'exam_report','lab_report','outpatient_note','discharge_summary',
                     'imaging_report','prescription','billing','invoice','vaccine','other')),
  org              text,
  doc_date         date,
  status           text NOT NULL CHECK (status IN (
                     'uploaded','classified','parsed','structured','chunked',
                     'indexed','needs_review','confirmed','failed')),
  review_status    text NOT NULL DEFAULT 'none'
                     CHECK (review_status IN ('none','pending','partial','confirmed')),
  sha256           text NOT NULL,
  mime             text NOT NULL,
  file_path        text NOT NULL,
  file_size        bigint NOT NULL,
  page_count       int,
  parser           text,
  parser_version   text,
  document_version int NOT NULL DEFAULT 1,
  classify_conf    real,
  error_code       text,
  uploaded_by      text REFERENCES app_user(id),
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  deleted_at       timestamptz
);
CREATE UNIQUE INDEX doc_sha_uq ON document (household_id, sha256) WHERE deleted_at IS NULL;
CREATE INDEX doc_list_idx ON document (household_id, member_id, doc_date DESC)
  WHERE deleted_at IS NULL;

CREATE TABLE document_page (
  document_id  text NOT NULL REFERENCES document(id) ON DELETE CASCADE,
  page_no      int NOT NULL,
  width_pt     real NOT NULL,
  height_pt    real NOT NULL,
  route        text NOT NULL CHECK (route IN ('text','ocr')),
  text         text,
  PRIMARY KEY (document_id, page_no)
);

CREATE TABLE block (
  id            text PRIMARY KEY,
  document_id   text NOT NULL REFERENCES document(id) ON DELETE CASCADE,
  page_no       int NOT NULL,
  block_type    text NOT NULL CHECK (block_type IN ('title','paragraph','table','figure','header','footer','list')),
  bbox          real[] NOT NULL,               -- [x0,y0,x1,y1] PDF 点
  text          text,
  table_data    jsonb,                          -- 见 04 第 5.2 节
  conf          real NOT NULL DEFAULT 0.99,
  reading_order int NOT NULL DEFAULT 0
);
CREATE INDEX ON block (document_id, page_no, reading_order);
```

### 2.3 结构化记录

```sql
CREATE TABLE analyte (
  id             text PRIMARY KEY,             -- 'creatinine'
  canonical_name text NOT NULL,
  aliases        jsonb NOT NULL DEFAULT '[]',
  default_unit   text,
  category       text,                          -- 肝功能/肾功能/血脂...
  status         text NOT NULL DEFAULT 'active' CHECK (status IN ('active','candidate','merged')),
  merged_into    text REFERENCES analyte(id)
);

CREATE TABLE lab_result (
  id            text PRIMARY KEY,
  household_id  text NOT NULL,
  member_id     text NOT NULL REFERENCES member(id),
  document_id   text NOT NULL REFERENCES document(id) ON DELETE CASCADE,
  block_id      text REFERENCES block(id) ON DELETE SET NULL,
  page_no       int NOT NULL,
  row_no        int NOT NULL,
  analyte_id    text REFERENCES analyte(id),
  raw_name      text NOT NULL,
  raw_value     text,
  value_num     numeric(18,6),
  value_text    text,
  unit_raw      text,
  unit_norm     text,
  ref_raw       text,
  ref_low       numeric(18,6),
  ref_high      numeric(18,6),
  ref_text      text,
  ref_by_sex    jsonb,
  flag          text NOT NULL DEFAULT 'unknown'
                  CHECK (flag IN ('H','L','N','unknown')),
  flag_source   text NOT NULL DEFAULT 'derived'
                  CHECK (flag_source IN ('source','derived','unknown')),
  specimen      text,
  confidence    real NOT NULL,
  review_status text NOT NULL DEFAULT 'auto'
                  CHECK (review_status IN ('auto','pending','confirmed','rejected')),
  original_value jsonb,                         -- 用户修改前的值
  bbox          real[],
  chunk_id      text,
  created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX lr_member_analyte ON lab_result (household_id, member_id, analyte_id, document_id);
CREATE INDEX lr_doc ON lab_result (document_id);
```

`clinical_event`、`medication`、`cost_item`、`invoice` 同构简化：

```sql
CREATE TABLE clinical_event (
  id            text PRIMARY KEY,
  household_id  text NOT NULL,
  member_id     text NOT NULL REFERENCES member(id),
  document_id   text NOT NULL REFERENCES document(id) ON DELETE CASCADE,
  event_type    text NOT NULL CHECK (event_type IN ('outpatient','inpatient','exam','imaging','vaccine','other')),
  visit_date    date,
  org           text,
  department    text,
  chief_complaint text,
  diagnosis     text[],
  doctor        text,
  page_no       int,
  confidence    real NOT NULL DEFAULT 0.9,
  review_status text NOT NULL DEFAULT 'auto'
);

CREATE TABLE medication (
  id            text PRIMARY KEY,
  household_id  text NOT NULL,
  member_id     text NOT NULL REFERENCES member(id),
  document_id   text NOT NULL REFERENCES document(id) ON DELETE CASCADE,
  drug_name     text NOT NULL,
  spec          text,
  dose_text     text,                           -- "50μg"
  frequency     text,                           -- "qd" / "每日一次"
  route         text,
  start_date    date,
  end_date      date,
  days          int,
  confidence    real NOT NULL DEFAULT 0.9,
  review_status text NOT NULL DEFAULT 'auto'
);

CREATE TABLE cost_item (
  id               text PRIMARY KEY,
  household_id     text NOT NULL,
  member_id        text NOT NULL REFERENCES member(id),
  document_id      text NOT NULL REFERENCES document(id) ON DELETE CASCADE,
  item_name        text NOT NULL,
  category         text,
  unit_price_cents bigint,
  qty              numeric(12,3),
  amount_cents     bigint,
  insurance_cents  bigint,
  self_pay_cents   bigint,
  page_no          int
);

CREATE TABLE invoice (
  id           text PRIMARY KEY,
  household_id text NOT NULL,
  member_id    text NOT NULL REFERENCES member(id),
  document_id  text NOT NULL REFERENCES document(id) ON DELETE CASCADE,
  invoice_no   text,
  issue_date   date,
  total_cents  bigint,
  payer        text,
  org          text
);
```

### 2.4 文本块与向量

```sql
CREATE TABLE chunk_parent (
  id            text PRIMARY KEY,
  household_id  text NOT NULL,
  member_id     text NOT NULL,
  document_id   text NOT NULL REFERENCES document(id) ON DELETE CASCADE,
  page_from     int,
  page_to       int,
  heading_path  text[] NOT NULL DEFAULT '{}',
  text          text NOT NULL,
  token_count   int,
  is_current    boolean NOT NULL DEFAULT true,
  superseded_at timestamptz
);

CREATE TABLE chunk (
  id               text PRIMARY KEY,
  parent_id        text NOT NULL REFERENCES chunk_parent(id) ON DELETE CASCADE,
  household_id     text NOT NULL,
  member_id        text NOT NULL,
  document_id      text NOT NULL REFERENCES document(id) ON DELETE CASCADE,
  document_version int NOT NULL,
  doc_type         text NOT NULL,
  doc_date         date,
  org              text,
  page_no          int NOT NULL,
  bbox             real[],
  char_start       int,
  char_end         int,
  heading_path     text[] NOT NULL DEFAULT '{}',
  text             text NOT NULL,
  dense            vector(1024),
  sparse           sparsevec(250002),
  tsv              tsvector,
  chunk_version    int NOT NULL DEFAULT 1,
  is_current       boolean NOT NULL DEFAULT true,
  superseded_at    timestamptz,
  model_rev        text NOT NULL,
  created_at       timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX chunk_dense_idx ON chunk USING hnsw (dense vector_cosine_ops)
  WITH (m = 16, ef_construction = 64);
CREATE INDEX chunk_tsv_idx ON chunk USING gin (tsv);
CREATE INDEX chunk_scope_idx ON chunk (household_id, member_id, is_current, doc_date DESC);
CREATE INDEX chunk_doc_idx ON chunk (document_id, is_current);
```

M1.1 实装差异（迁移 `0002_m1_ingest`）：

- `sparse sparsevec` 与 `tsv tsvector` 两列**没有建**。本轮没有稀疏向量模型，也没有中文分词器（官方 pgvector 镜像里没有 pg_jieba）。
- 字面召回改用 `pg_trgm`：`CREATE EXTENSION pg_trgm` + `CREATE INDEX chunk_trgm_idx ON chunk USING gin (text gin_trgm_ops)`，查询走 `similarity()` / `ILIKE`。
- `dense vector(1024)` 建了但只写 NULL，`model_rev` 固定 `"none"`；接 bge-m3 时再补回填任务与 HNSW 索引。
- 代价：升级到向量检索需要一次新迁移补列与索引，旧数据要重新 embed；好处是当前镜像不用换、CI 不用装分词扩展。

M3 实装差异（迁移 `0004_m3_vector_index`）：

- HNSW 索引在本迁移补上：`chunk_dense_hnsw_idx USING hnsw (dense vector_cosine_ops) WITH (m=16, ef_construction=64)`；downgrade 删索引。只收 `dense IS NOT NULL` 的行，`model_rev="none"` 的旧 chunk 重跑 embed 后自动进入索引。
- 嵌入模型是 `qwen3-embedding:0.6b`（1024 维，Ollama `/api/embed`），写入时 `model_rev` 记模型名。查询侧由 `retrieve/search.py` 在会话内 `SET LOCAL hnsw.ef_search = 80`；`iterative_scan` 未开——单家庭 chunk 量级在千级，过滤感知扫描测不出收益，20 万 chunk 规模（NFR-04）再按 docs/05 第 4.1 节开启。
- `sparse` 与 `tsv` 两列仍不存在：`qwen3-embedding` 不出稀疏向量，pgvector 镜像仍无 pg_jieba。字面召回继续走 `pg_trgm`（`chunk_trgm_idx`）。

说明：

- `m=16 / ef_construction=64` 是 pgvector 的常用默认；单机 20 万行建索引在分钟级。
- `sparse` 不建 ANN 索引：单家庭规模下顺序扫描足够，且 `sparsevec` 目前没有 HNSW 支持。
- `tsv` 由触发器从 `text` 生成，配置用 `fhk_zh`（pg_jieba 的 `jiebacfg`）：

```sql
CREATE TEXT SEARCH CONFIGURATION fhk_zh (PARSER = jieba);
CREATE TRIGGER chunk_tsv_trg BEFORE INSERT OR UPDATE OF text ON chunk
FOR EACH ROW EXECUTE FUNCTION tsvector_update_trigger(tsv, 'fhk_zh', text);
```

### 2.5 提醒

```sql
CREATE TABLE reminder (
  id            text PRIMARY KEY,
  household_id  text NOT NULL,
  member_id     text NOT NULL REFERENCES member(id),
  kind          text NOT NULL CHECK (kind IN ('medication','followup','exam','vaccine','custom')),
  title         text NOT NULL,
  detail        text,
  rrule         text NOT NULL,                  -- 'FREQ=DAILY;INTERVAL=1;COUNT=14' + TZID
  dtstart       timestamptz NOT NULL,
  timezone      text NOT NULL,
  rrule_end     timestamptz,
  source        text NOT NULL CHECK (source IN ('user','agent')),
  source_document_id text REFERENCES document(id) ON DELETE SET NULL,
  source_page   int,
  status        text NOT NULL DEFAULT 'active'
                  CHECK (status IN ('proposed','active','paused','ended')),
  created_by    text REFERENCES app_user(id),
  confirmed_at  timestamptz,
  created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE occurrence (
  id           text PRIMARY KEY,
  reminder_id  text NOT NULL REFERENCES reminder(id) ON DELETE CASCADE,
  due_at       timestamptz NOT NULL,
  status       text NOT NULL DEFAULT 'pending'
                 CHECK (status IN ('pending','sent','done','skipped','snoozed','missed')),
  snooze_until timestamptz,
  created_at   timestamptz NOT NULL DEFAULT now(),
  UNIQUE (reminder_id, due_at)
);
CREATE INDEX occ_due ON occurrence (status, due_at) WHERE status = 'pending';

CREATE TABLE delivery (
  id            text PRIMARY KEY,
  occurrence_id text NOT NULL REFERENCES occurrence(id) ON DELETE CASCADE,
  reminder_id   text NOT NULL,
  channel       text NOT NULL CHECK (channel IN ('inapp','webpush','email')),
  sent_at       timestamptz NOT NULL DEFAULT now(),
  read_at       timestamptz,
  error         text,
  UNIQUE (occurrence_id, channel)              -- 一次提醒在每个渠道只投递一次
);
```

### 2.6 会话、任务、审计

```sql
CREATE TABLE conversation (
  id           text PRIMARY KEY,
  household_id text NOT NULL,
  user_id      text REFERENCES app_user(id),
  member_scope text NOT NULL,                   -- member_id 或 'all'
  title        text,
  created_at   timestamptz NOT NULL DEFAULT now(),
  last_active  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE message (
  id              text PRIMARY KEY,
  conversation_id text NOT NULL REFERENCES conversation(id) ON DELETE CASCADE,
  role            text NOT NULL CHECK (role IN ('user','assistant','system')),
  content_md      text NOT NULL,
  intent          text,
  degraded        boolean NOT NULL DEFAULT false,
  latency_ms      int,
  created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE message_citation (
  id          text PRIMARY KEY,
  message_id  text NOT NULL REFERENCES message(id) ON DELETE CASCADE,
  handle      text NOT NULL,                    -- S1
  chunk_id    text NOT NULL,
  document_id text NOT NULL,
  page_no     int,
  bbox        real[],
  quote       text,
  verified    boolean NOT NULL DEFAULT false,
  verify_level text CHECK (verify_level IN ('L1','L2','L3'))
);

CREATE TABLE job (
  id            text PRIMARY KEY,
  household_id  text NOT NULL,
  type          text NOT NULL,                  -- ingest | reindex | purge | export
  payload       jsonb NOT NULL,
  status        text NOT NULL DEFAULT 'queued'
                  CHECK (status IN ('queued','running','succeeded','failed','cancelled')),
  attempts      int NOT NULL DEFAULT 0,
  run_after     timestamptz NOT NULL DEFAULT now(),
  locked_by     text,
  locked_at     timestamptz,
  last_error    text,
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX job_ready ON job (status, run_after) WHERE status = 'queued';

CREATE TABLE ingest_run (
  id             text PRIMARY KEY,
  document_id    text NOT NULL,
  document_version int NOT NULL,
  parser         text,
  stage_timings  jsonb NOT NULL,                -- {"parse_ms":..., "embed_ms":...}
  row_count      int,
  avg_conf       real,
  pending_fields int,
  created_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE qa_trace (
  id            text PRIMARY KEY,
  conversation_id text NOT NULL,
  message_id    text,
  intent        text,
  risk          text,
  candidates    jsonb,                          -- [{chunk_id, score, source}] 不存正文
  reranked      jsonb,
  retries       int,
  citation_stats jsonb,                         -- {kept, dropped_l1, dropped_l2}
  degraded      boolean,
  latency_ms    int,
  created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE audit_log (
  id           bigserial PRIMARY KEY,
  household_id text NOT NULL,
  actor_id     text,
  action       text NOT NULL,                   -- document.delete / member.export / settings.model.enable
  target_type  text,
  target_id    text,
  detail       jsonb NOT NULL DEFAULT '{}',     -- 不含正文
  ip           inet,
  created_at   timestamptz NOT NULL DEFAULT now()
);
```

## 3. 迁移与版本

- Alembic，单 head，文件名 `YYYYMMDDHHMM_<slug>.py`。
- 破坏性变更（删列、改类型）必须两步：先加新列双写，再在下一版本删旧列。
- 迁移里禁止写业务数据（除词典 `analyte` 与 text search config 的初始化）。
- 回滚要求：每个迁移必须能 `downgrade()` 到上一版本且不丢用户数据（删表类迁移的 downgrade 只重建结构）。

## 4. REST 接口

前缀 `/api`。鉴权：`HttpOnly + SameSite=Lax` 会话 Cookie，写操作带 `X-CSRF-Token`。

### 4.1 资源

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/auth/login` | 邮箱 + 密码，返回会话 Cookie |
| POST | `/auth/logout` | 注销 |
| GET | `/me` | 当前用户、角色、可访问成员 |
| GET/POST | `/members` | 列表 / 新建 |
| GET/PATCH/DELETE | `/members/{id}` | 详情 / 修改 / 删除（二次确认，级联） |
| POST | `/documents` | 上传（multipart，`member_id` + 文件） |
| GET | `/documents` | 列表，支持 `member_id, doc_type, from, to, q, page, size` |
| GET | `/documents/{id}` | 元数据 + 状态 + 待确认数量 |
| GET | `/documents/{id}/file` | 原件（PDF/图片），支持 `Range` |
| GET | `/documents/{id}/pages/{n}.png` | 页面渲染图（缓存） |
| GET | `/documents/{id}/blocks` | 块列表（含 bbox），供高亮层 |
| POST | `/documents/{id}/reprocess` | 换解析器/重跑，body `{parser?, from_stage?}` |
| DELETE | `/documents/{id}` | 删除（真删 + 审计） |
| GET | `/reviews` | 待确认队列 `?member_id&priority` |
| POST | `/reviews/{id}/confirm` | 确认或修正单条（body 含修正值） |
| POST | `/reviews/batch-confirm` | 批量确认（仅 high 档） |
| GET | `/members/{id}/lab-results` | `?analyte_id&from&to&flag` |
| GET | `/members/{id}/lab-trend` | `?analyte_id&from&to` → 序列 + 单位分组 |
| GET | `/members/{id}/timeline` | 事件时间线 |
| GET | `/members/{id}/costs` | 年度/机构汇总 + 对账 |
| POST | `/qa/ask` | SSE 流式问答 |
| GET | `/conversations` / `/conversations/{id}/messages` | 会话与消息 |
| POST | `/reminders` | 新建提醒 |
| PATCH | `/reminders/{id}` | 改规则/暂停/结束 |
| GET | `/reminders` / `/occurrences` | 规则列表 / 到期列表 |
| POST | `/occurrences/{id}/done` \| `/skip` \| `/snooze` | 处理单次 |
| GET | `/reminders/suggestions` | agent 建议（`status=proposed`） |
| POST | `/reminders/suggestions/{id}/accept` \| `/reject` | 采纳/拒绝 |
| GET | `/settings` / PATCH `/settings` | 模型、通知、隐私开关 |
| POST | `/export` | 导出整包（异步 job，完成后给下载链接） |
| GET | `/metrics` | Prometheus 文本（仅本机） |

### 4.2 上传

```http
POST /api/documents
Content-Type: multipart/form-data
Idempotency-Key: <uuid>

member_id=mem_01H...&file=@2026体检.pdf
```

```json
201 Created
{
  "document_id": "doc_01H...",
  "job_id": "job_01H...",
  "status": "uploaded",
  "duplicate": false
}
```

重复文件（同 `sha256`）：`200` + `{"duplicate": true, "document_id": "doc_existing"}`，不新建。

### 4.3 问答（SSE）

```http
POST /api/qa/ask
Content-Type: application/json

{"conversation_id": "cv_01H...", "member_id": "mem_01H...", "question": "我爸肌酐这三年怎么变的"}
```

```
event: route
data: {"intent":"structured","member_scope":"mem_01H..."}

event: evidence
data: {"handles":[{"h":"S1","doc":"2026 体检","page":2,"snippet":"肌酐 112 μmol/L 参考 57-97 ↑"}]}

event: token
data: {"text":"2023 年到 2026 年共 3 次记录："}

event: citation
data: {"h":"S1","document_id":"doc_01H...","page_no":2,"bbox":[72,330,523,348]}

event: done
data: {"message_id":"msg_01H...","latency_ms":3120,"degraded":false}
```

### 4.4 错误码

| HTTP | code | 含义 | 前端行为 |
| --- | --- | --- | --- |
| 400 | `invalid_argument` | 参数缺失/格式错 | 表单提示 |
| 401 | `unauthenticated` | 未登录/会话过期 | 跳登录 |
| 403 | `forbidden_member` | 无权访问该成员 | 提示并禁止 |
| 404 | `not_found` | 资源不存在或已删除 | 空态 |
| 409 | `duplicate_document` | 文件已存在 | 跳已有文档 |
| 409 | `state_conflict` | 文档状态不允许该操作 | 刷新 |
| 413 | `file_too_large` | 超过 50MB | 提示压缩/拆分 |
| 422 | `unsupported_format` | 格式不支持 | 提示支持列表 |
| 429 | `rate_limited` | 上传/问答过频 | 退避提示 |
| 500 | `internal_error` | 未预期错误 | 报错 + request_id |
| 503 | `model_unavailable` | 模型服务不可用 | 降级提示 |
| 504 | `timeout` | 处理超时 | 建议重试 |

错误体统一：

```json
{"error": {"code": "model_unavailable", "message": "模型服务暂不可用", "request_id": "req_01H..."}}
```

### 4.2.1 M1.1 实装差异

- 上传是**同步**的：`POST /api/documents` 落盘后当场跑解析，返回 201 时文档已经是 `indexed` 或 `needs_review`，没有异步 job 队列。大文件会让请求变慢（25MB 上限），换来的是前端不用轮询。
- `GET /api/documents/{id}` 多返回 `pages: [{page_no, width_pt, height_pt}]`，供前端按比例叠 bbox。
- 新增 `GET /api/documents/{id}/pages/{page_no}.png`：用 pymupdf 把该页渲染成 PNG（2x），缓存在 `data_dir/preview/`，走登录态鉴权。前端不解析 PDF，只显示图片 + 高亮框。
- `POST /api/qa/ask` 返回一次性 JSON（字段见 `AskOut`），**没有 SSE**；`risk` 为 null 表示正常回答，拒答时 `citations` 必为空。
- 说话人/多轮：请求体里只有 `member_id` + `question`，没有会话 id 与历史；多轮与指代在 M2。

### 4.2.2 M2 实装差异

新增与调整的接口：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/members/{id}/overview` | 概览聚合：`latest[]`（每指标最新一次）、`series[]`（有数值的趋势点）、`timeline[]`（文档时间线）、`document_count`、`pending_count` |
| GET | `/reminders?member_id=` | 规则列表，含 `next_due` 未来 3 次 |
| POST | `/reminders` | 建规则；`rrule` 必须带 `COUNT` 或 `UNTIL`，同一天 ≤4 次 |
| PATCH | `/reminders/{id}` | 改标题/备注/规则/状态；改规则只清未来 `pending` |
| DELETE | `/reminders/{id}` | 连带 occurrence/delivery 级联删除 |
| GET | `/notifications?unread_only=` | 已投递（`sent`/`missed`）的提醒流，按到点时间升序，附 `unread` |
| POST | `/notifications/{id}/read` | 标记已读（幂等） |
| POST | `/occurrences/{id}/action` | body `{action: done\|skip\|snooze, minutes}` |
| POST | `/qa/ask` | 增加可选 `conversation_id`；响应增加 `conversation_id` 与 `context_note` |

与 4.1 的差异：

- 没有 `/conversations` 列表、`/reviews`、`/reviews/batch-confirm`、`/members/{id}/costs`、`/settings`、`/export`、`/metrics`；本轮只现实装了的路径。
- `POST /occurrences/{id}/done|skip` 合成了一个 `/action`，顺延带 `minutes`（10–1440），避免四个几乎相同的端点。
- 提醒的 sweep 不在请求外后台跑：`GET /notifications`、`GET/PATCH /reminders` 时先展开并认领到期项。没有 worker，也就没有"没人访问也准时投递"。

## 5. 一致性与并发

| 场景 | 机制 |
| --- | --- |
| 同一文档并发重跑 | `job` 唯一约束 `(document_id, 'ingest')` + 状态机检查，第二个请求 409 |
| 提醒重复投递 | `occurrence(reminder_id, due_at)` 唯一 + 认领用 `FOR UPDATE SKIP LOCKED` |
| 上传重试 | `Idempotency-Key` 24 小时内去重 |
| 删除与检索并发 | 删除走事务：`document.deleted_at` → 删 chunk/lab_result → 提交；检索只读 `is_current AND deleted_at IS NULL` |
| 会话并发写 | 同 `conversation_id` 串行化（Redis 不用，用 PG `pg_advisory_xact_lock(hashtext(conversation_id))`） |

## 6. 备份与恢复

- 每日 `pg_dump -Fc` + 附件 `rsync`，保留 7 日增量 + 4 周完整。
- 恢复演练：`scripts/restore_check.sh` 在临时库导入最新 dump，校验行数与 chunk 抽查向量维度。
- 导出包格式：`export.zip` = `manifest.json`（版本、时间、成员列表）+ `data/*.parquet`（结构化）+ `files/`（原件）。导出默认加密（用户设密码）。

## 7. 验收

- `alembic upgrade head` 在空库与"上一版本库"上均成功，`downgrade` 可回退一版。
- 20 万 chunk 上执行 05 文的 dense SQL，P95 < 300ms（含 `iterative_scan`）。
- 上传同一文件两次，第二次返回 `duplicate=true` 且库中只有一条。
- 删除文档后，`chunk`、`lab_result`、`message_citation` 中不再有该文档可检索的行，审计日志有记录。
