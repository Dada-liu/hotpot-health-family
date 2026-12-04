# 数据模型与接口契约

状态：v0.1
上游：[03-architecture.md](03-architecture.md)、[04-document-pipeline.md](04-document-pipeline.md)、[05-retrieval-and-qa.md](05-retrieval-and-qa.md)
下游：[10-implementation.md](10-implementation.md)（迁移与实现顺序）

约定：本文的 DDL 是**目标契约**；v1 已实装的表以第 2.8 节为准，逐条差异登记在 2.3 / 2.4 / 2.8 / 4.2.x。**当前迁移与本文冲突时，先看第 2.8 节，再决定是改代码还是改文档**，不允许两边都当"待办"。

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

上图是**目标模型**。v1 实际有 20 张表；`clinical_event/medication/cost_item/invoice/message_citation` 未建，清单与处理方式见第 2.8 节。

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
  id             text PRIMARY KEY,
  code           text NOT NULL UNIQUE,
  name_cn        text NOT NULL,
  aliases        text[] NOT NULL DEFAULT '{}',
  default_unit   text,
  ref_low        double precision,
  ref_high       double precision,
  category       text                            -- 肝功能/肾功能/血脂...
);
```

契约里的 `status/merged_into`（候选与合并）未实装；v1 只有 20 项内置指标，词典缺项时整行丢弃，不建候选。

```sql
CREATE TABLE lab_result (
  id            text PRIMARY KEY,
  household_id  text NOT NULL,
  member_id     text NOT NULL,
  document_id   text NOT NULL REFERENCES document(id) ON DELETE CASCADE,
  page_no       int NOT NULL,
  bbox          real[],
  analyte_id    text REFERENCES analyte(id),
  analyte_name  text NOT NULL,
  value_text    text NOT NULL,
  value_num     double precision,
  unit          text,
  ref_low       double precision,
  ref_high      double precision,
  flag          text NOT NULL DEFAULT 'unknown',   -- high/low/normal/unknown（代码约束）
  measured_at   date,
  confidence    real NOT NULL DEFAULT 0.5,
  review_status text NOT NULL DEFAULT 'pending',   -- pending/confirmed/rejected（代码约束）
  source_text   text NOT NULL,                     -- 原始行文本，供引用核验
  confirmed_by  text,                              -- 谁确认/忽略的
  confirmed_at  timestamptz,
  original_value jsonb,                            -- 首次人工修改前的值
  created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX lr_member_analyte ON lab_result (household_id, member_id, analyte_id, document_id);
CREATE INDEX lr_doc ON lab_result (document_id);
```

与目标设计的差异（决策：文档已修改（和代码对齐））：

- `raw_name/raw_value/unit_raw/unit_norm/ref_raw/ref_text/ref_by_sex/flag_source/row_no/block_id/chunk_id/specimen` 均未建；`analyte_name` 即规范名，`unit` 即原文单位，`value_text` 即原值文本。`original_value` 已建，只存首次人工修改前的快照。
- `flag` 域是 `high/low/normal/unknown`，不是 `H/L/N`；`flag_source` 不存在（原文 ↑/↓ 只留在 `source_text`）。
- `member_id` 没有外键（删除成员时由 `purge_member` 显式清文档，级联删除 lab_result）。
- `review_status` 没有 `auto`：所有新抽取行都是 `pending`。
- 这里没有 `document_version`：v1 不做版本化重跑，重新导入按 sha256 去重。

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
  kind          text NOT NULL,                  -- 目前只有 ingest
  dedupe_key    text,                           -- 同一 kind 下防重复入队
  payload       jsonb NOT NULL,
  status        text NOT NULL DEFAULT 'queued'
                  CHECK (status IN ('queued','running','succeeded','failed')),
  attempts      int NOT NULL DEFAULT 0,
  max_attempts  int NOT NULL DEFAULT 3,
  run_after     timestamptz NOT NULL DEFAULT now(),
  locked_at     timestamptz,
  error_code    text,
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX job_claim_idx ON job (status, run_after);
CREATE UNIQUE INDEX job_active_uq ON job (kind, dedupe_key)
  WHERE status IN ('queued','running') AND dedupe_key IS NOT NULL;

CREATE TABLE ingest_run (
  id             text PRIMARY KEY,
  document_id    text NOT NULL,
  household_id   text NOT NULL,
  parser         text,
  parser_version text,
  status         text NOT NULL,                 -- indexed / needs_review / failed
  page_count     int,
  char_count     int NOT NULL DEFAULT 0,
  lab_rows       int NOT NULL DEFAULT 0,
  avg_confidence real,
  duration_ms    int NOT NULL DEFAULT 0,
  error_code     text,
  created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ingest_run_doc_idx ON ingest_run (document_id, created_at);

CREATE TABLE qa_trace (
  id            text PRIMARY KEY,
  household_id  text NOT NULL,
  user_id       text,
  member_scope  text NOT NULL,                  -- 成员 id | 'all'
  question      text NOT NULL,                  -- 30 天后清理
  intent        text NOT NULL,
  degraded      boolean NOT NULL DEFAULT false,
  latency_ms    int,
  candidates    jsonb NOT NULL DEFAULT '[]',    -- [{chunk_id, score, source}] 不存正文
  citations     jsonb NOT NULL DEFAULT '[]',    -- [{handle, kind, document_id, page_no}]
  created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX qa_trace_household_idx ON qa_trace (household_id, created_at);

CREATE TABLE audit_log (
  id           bigserial PRIMARY KEY,
  household_id text,
  actor_id     text,
  action       text NOT NULL,                   -- document.delete / member.export / settings.model.enable
  target_type  text,
  target_id    text,
  detail       jsonb NOT NULL DEFAULT '{}',     -- 不含正文
  ip           inet,
  created_at   timestamptz NOT NULL DEFAULT now()
);
```

M5 实装差异（迁移 `0006_audit_log`）：`household_id` 允许 NULL（未知邮箱的失败登录没有家庭归属），`ip` 用 `text(45)` 而不是 `inet`（测试客户端主机名不是合法 inet 字面量）；动作清单见 [09-security-privacy.md](09-security-privacy.md) 第 7 节。

### 2.7 家庭级设置（M4）

```sql
CREATE TABLE app_setting (
  id           text PRIMARY KEY,
  household_id text NOT NULL UNIQUE REFERENCES household(id) ON DELETE CASCADE,
  config       jsonb NOT NULL DEFAULT '{}',     -- 只存与 env 默认值的差集，按 section 分组
  revision     int  NOT NULL DEFAULT 1,         -- 乐观锁 + 模型客户端缓存键
  updated_by   text REFERENCES app_user(id),
  updated_at   timestamptz NOT NULL DEFAULT now()
);
```

- 没有行 = 全部走 env 默认（`FHK_*`，见 `app/core/config.py`）；`config` 里只存 owner 改过的字段，未触碰的字段跟随 env 变化。
- `config` 形状：`{"embed": {...}, "rerank": {...}, "llm": {...}, "ocr": {...}, "retrieval": {...}}`，字段与默认值见 4.2.3。加载时按 Pydantic schema 校验，损坏时回退纯默认（业务降级，不 500）。
- `revision` 两个用途：PUT 乐观锁（不一致 409）；模型客户端按 `(household_id, revision)` 缓存，保存后旧客户端关闭替换，下一条请求即生效。
- 迁移：`0005_m4_app_setting`（upgrade 建表；downgrade 删表，无数据损失之外的状态）。
- 不存明文密钥：第一版本地 Ollama 无 key；后续如需 `api_key`，必须用 `secret_key` 加密存储，GET 只返回 `has_key`。

## 2.8 v1 实际表与未建表（迁移 0001–0009）

v1（M0–M6）实际建了 **20 张表**：

`household`、`app_user`、`member`、`document`、`document_page`、`block`、`chunk_parent`、`chunk`、`analyte`、`lab_result`、`reminder`、`occurrence`、`delivery`、`conversation`、`message`、`app_setting`、`audit_log`、`qa_trace`、`ingest_run`、`job`。

契约里出现、但**没有建**的表，以及怎么处理：

| 未建表 | 影响 | 怎么处理 |
| --- | --- | --- |
| `clinical_event` / `medication` / `cost_item` / `invoice` | 就诊时间线、用药、费用、发票类问题无法结构化回答 | 文档保持不变（待修改代码）。触发条件：这些类别进评测集或用户明确要求 |
| `message_citation` | 引用只随响应返回，不落库；刷新后无法回看某条答案的引用 | 文档保持不变（待修改代码）。当前 `message` 只存正文与 intent |

`chunk` 的实际列也没有 `sparse` 与 `tsv`（见 2.4 的 M1.1 / M3 注记）；`chunk_parent` 与 `chunk` 的 `heading_path` 存在但恒为 `[]`。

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
| POST | `/auth/bootstrap` | 首次初始化家庭与 owner（仅一次，重复 409 `already_initialized`） |
| POST | `/auth/login` | 邮箱 + 密码，返回会话 Cookie |
| POST | `/auth/logout` | 注销当前会话 |
| POST | `/auth/logout-all` | 吊销该账号全部会话（`session_epoch + 1`） |
| GET | `/auth/me` | 当前用户、角色、可访问成员 |
| GET/POST | `/members` | 列表 / 新建 |
| GET/PATCH/DELETE | `/members/{id}` | 详情 / 修改 / 删除（二次确认，级联） |
| GET | `/members/{id}/overview` | 概览：`latest[]`、`series[]`、`timeline[]`、`document_count`、`pending_count` |
| POST | `/documents` | 上传（multipart，`member_id` + 单文件） |
| GET | `/documents` | 列表，支持 `member_id, doc_type, from, to, q, page, size`；返回 `{items,total,page,size}` |
| GET | `/documents/trash` | 回收站（7 天内软删除的文档） |
| GET | `/documents/{id}` | 元数据 + 状态 + 页面尺寸 + 待确认数量 |
| GET | `/documents/{id}/file` | 原件（PDF），支持 `Range` |
| GET | `/documents/{id}/pages/{n}.png` | 页面渲染图（缓存） |
| PATCH | `/documents/{id}/results/{result_id}` | 修改单条指标，或 `review_status=confirmed/rejected/pending` 逐项处置 |
| POST | `/documents/{id}/confirm` | 整份确认待确认指标 |
| DELETE | `/documents/{id}` | 软删除进回收站（7 天）+ 审计 |
| POST | `/documents/{id}/restore` | 从回收站恢复 |
| DELETE | `/documents/{id}/purge` | 彻底删除（仅回收站内文档） |
| POST | `/qa/ask` | 一次性 JSON 问答；`member_scope=self/all`，返回 `series` |
| POST | `/qa/ask/stream` | SSE 问答：route/evidence/token/citation/warning/done |
| GET | `/jobs/{id}` | 异步任务状态（upload 在 worker 模式返回 202 + `job_id`） |
| GET/POST | `/reminders` | 规则列表（含未来 5 次）/ 新建 |
| PATCH/DELETE | `/reminders/{id}` | 改规则 / 删除 |
| GET | `/notifications` | 已投递提醒流（`sent`/`missed`），触发 sweep |
| POST | `/notifications/{id}/read` | 标记已读（幂等） |
| POST | `/occurrences/{id}/action` | `{action: done\|skip\|snooze, minutes}` |
| GET/PUT | `/settings/models` | 读取 / 保存家庭级模型与检索配置 |
| POST | `/settings/models/test` | 分组连通性测试 |
| POST/GET | `/settings/models/reindex` | 启动 / 查询重建索引 |
| GET | `/healthz` | 存活与依赖检查（不在 `/api` 下） |

契约里列出、但 v1 **未实装**的路径：`GET /me`（实为 `/auth/me`）、`/documents` 的 `doc_type/from/to/q/page/size` 筛选、`POST /documents/{id}/reprocess`、`GET /reviews` 与 `/reviews/*`（由 `PATCH .../results/{id}` + `POST .../confirm` 替代）、`/members/{id}/lab-results|lab-trend|timeline|costs`（概览接口只给聚合）、`/conversations*`、`POST /export`、`GET /metrics`。决策：文档已修改（和代码对齐）（已实装路径以此表为准）；`/reviews` 与筛选参数属于还没做，见 4.2.2。

### 4.2 上传

```http
POST /api/documents
Content-Type: multipart/form-data

member_id=mem_01H...&file=@2026体检.pdf
```

```json
201 Created
{
  "document_id": "doc_01H...",
  "status": "indexed",
  "duplicate": false,
  "document": { "id": "doc_01H...", "doc_type": "lab_report", "review_status": "pending", "...": "..." }
}
```

重复文件（同 `sha256`）：`200` + `{"duplicate": true, "document_id": "doc_existing"}`，不新建。

M5 实装：没有 `Idempotency-Key` 头（去重只靠 `sha256`）；没有 `job_id`；`status` 是**同步处理后的最终状态**（`indexed` / `needs_review`），不是 `uploaded`。响应多一个 `document` 对象，前端不必再拉一次详情。

支持的文件（按 magic bytes 判定，扩展名交叉校验，不信 content-type）：PDF；JPG/JPEG、PNG、WebP、BMP、TIFF（多页全收）、HEIC/HEIF。图片在上传时转成多页 PDF 落库（`mime=application/pdf`，`file_size` 为转换后大小，重复检测用原始上传字节的 `sha256`），随后走统一的解析/OCR 管线，页图与 bbox 行为与 PDF 一致。单文件 ≤ 25MB。

### 4.3 问答

```http
POST /api/qa/ask/stream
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

M6 实装：`/api/qa/ask/stream` 按上例下发 SSE；`done` 事件额外带完整 `result`（AskOut），供前端补齐 `series`。一次性 JSON 仍由 `POST /api/qa/ask` 提供：

```json
{
  "intent": "structured",
  "answer": "档案里的记录：……",
  "citations": [{"handle": "S1", "kind": "lab", "document_id": "doc_01H...", "page_no": 2, "bbox": [72, 330, 523, 348], "title": "2026-03-14 体检报告", "snippet": "肌酐 112 57-97 μmol/L ↑", "unconfirmed": true}],
  "risk": null,
  "note": "其中部分内容来自尚未确认的自动识别，请对照原报告核对。",
  "degraded": false,
  "latency_ms": 812,
  "conversation_id": "cv_01H...",
  "context_note": null
}
```

`risk` 非空表示拒答（`citations` 必为空）；`note` 承担降级说明与未确认提示。

### 4.4 错误码

| HTTP | code | 含义 | 前端行为 |
| --- | --- | --- | --- |
| 400 | `invalid_argument` | 参数缺失/格式错（含 Pydantic 校验，带 `details`） | 表单提示 |
| 400 | `invalid_image` | 图片损坏或无法解码 | 提示重新导出/拍摄 |
| 400 | `image_too_large` | 图片像素超 50MP 上限 | 提示压缩后再导入 |
| 400 | `external_url_forbidden` | base_url 指向公网且未开 `FHK_ALLOW_EXTERNAL` | 红字隐私提示 |
| 400 | `bad_request` | 请求语义不合法（如提醒 `dtstart` 无时区） | 提示修正 |
| 400 | `bad_rrule` | RRULE 非法、无 `COUNT/UNTIL`、单日 > 4 次 | 提示改规则 |
| 400 | `confirmation_mismatch` | 删除成员时输入的姓名不符 | 提示重输 |
| 400 | `weak_password` | 口令不满足最小长度 | 提示规则 |
| 401 | `unauthenticated` | 未登录/会话过期 | 跳登录 |
| 401 | `invalid_credentials` | 邮箱或口令不正确 | 提示重试 |
| 403 | `forbidden_role` | 角色无权执行（如 viewer 删除、非 owner 改设置） | 提示并禁止 |
| 403 | `account_disabled` | 账号已停用 | 提示联系 owner |
| 403 | `forbidden_csrf` | 写操作缺少或错误的 CSRF 令牌 | 刷新页面重试 |
| 404 | `not_found` | 资源不存在、已删除，或无权访问（不泄露存在性） | 空态 |
| 409 | `already_initialized` | 已初始化，重复 bootstrap | 跳登录 |
| 409 | `revision_conflict` | 设置被他人先行修改 | 提示刷新后重试 |
| 409 | `reindex_running` | 重建索引进行中，重复触发 | 显示进度 |
| 413 | `file_too_large` | 超过 25MB 或 300 页 | 提示压缩/拆分 |
| 415 | `unsupported_media` | 格式不支持、扩展名与内容不符、缺 HEIC 解码器 | 提示支持列表 |
| 500 | `internal_error` | 未预期错误 | 报错 + request_id |
| 500 | `parse_failed` | 页面渲染失败（预览图） | 提示重试 |

与目标契约的差异（决策：文档已修改（和代码对齐））：

- `duplicate_document` 不返回 409：重复文件是 **200 + `duplicate=true`**，前端跳已有文档。
- `forbidden_member` 未使用：无权访问成员/文档统一 **404 `not_found`**，避免通过状态码枚举他人 id。M5 越权测试按 404 断言。
- `state_conflict`、`rate_limited`、`model_unavailable`、`timeout` 未使用：没有异步状态机与限流；模型故障按 05 §12 降级为 **200 + 降级答案**，不冒泡 5xx。

错误体统一：

```json
{"error": {"code": "not_found", "message": "资源不存在", "request_id": "req_01H..."}}
```

### 4.2.1 M1.1 实装差异

- 上传是**同步**的：`POST /api/documents` 落盘后当场跑解析，返回 201 时文档已经是 `indexed` 或 `needs_review`，没有异步 job 队列。大文件会让请求变慢（25MB 上限），换来的是前端不用轮询。
- `GET /api/documents/{id}` 多返回 `pages: [{page_no, width_pt, height_pt}]`，供前端按比例叠 bbox。
- 新增 `GET /api/documents/{id}/pages/{page_no}.png`：用 pymupdf 把该页渲染成 PNG（2x），缓存在 `data_dir/preview/`，走登录态鉴权。前端不解析 PDF，只显示图片 + 高亮框。
- `POST /api/qa/ask` 返回一次性 JSON，`POST /api/qa/ask/stream` 返回 SSE；两者字段语义一致，`risk` 为 null 表示正常回答，拒答时 `citations` 必为空。SSE 的 `token` 是生成完成后分块，不是模型逐 token。
- 说话人/多轮：请求体里只有 `member_id` + `question`，没有会话 id 与历史；多轮与指代在 M2。

### 4.2.2 M2 实装差异

新增与调整的接口：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/members/{id}/overview` | 概览聚合：`latest[]`（每指标最新一次）、`series[]`（有数值的趋势点）、`timeline[]`（文档时间线）、`document_count`、`pending_count` |
| GET | `/reminders?member_id=` | 规则列表，含 `next_due` 未来 5 次 |
| POST | `/reminders` | 建规则；`rrule` 必须带 `COUNT` 或 `UNTIL`，同一天 ≤4 次 |
| PATCH | `/reminders/{id}` | 改标题/备注/规则/状态；改规则只清未来 `pending` |
| DELETE | `/reminders/{id}` | 连带 occurrence/delivery 级联删除 |
| GET | `/notifications?unread_only=` | 已投递（`sent`/`missed`）的提醒流，按到点时间升序，附 `unread` |
| POST | `/notifications/{id}/read` | 标记已读（幂等） |
| POST | `/occurrences/{id}/action` | body `{action: done\|skip\|snooze, minutes}` |
| POST | `/qa/ask` | 增加可选 `conversation_id`；响应增加 `conversation_id` 与 `context_note` |

与 4.1 的差异：

- 没有 `/conversations` 列表、`/reviews`、`/reviews/batch-confirm`、`/members/{id}/costs`、`/settings`、`/export`、`/metrics`；本轮只现实装了的路径。
- `citations[]` 增加 `unconfirmed`：来源文档尚未确认时为 `true`；此时 `note` 同时给出"其中部分内容来自尚未确认的自动识别，请对照原报告核对"。
- `POST /occurrences/{id}/done|skip` 合成了一个 `/action`，顺延带 `minutes`（10–1440），避免四个几乎相同的端点。
- 提醒的 sweep 不在请求外后台跑：`GET /notifications`、`GET/PATCH /reminders` 时先展开并认领到期项。没有 worker，也就没有"没人访问也准时投递"。

### 4.2.3 M4 实装差异（设置）

新增 `/api/settings/**`，全部 `require_owner`（member/viewer 403，未登录 401）：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/settings/models` | 生效配置 + `defaults`（env 默认）+ 逐字段来源 `sources`（db/default）+ `revision`/`updated_at`/`updated_by` + 各服务健康 `health`（embed/rerank/llm/ocr 的 ok、latency_ms、detail、model）+ `embed_stale_chunks` + 重建状态 `reindex` |
| PUT | `/settings/models` | 整体保存，body `{revision, config}`；返回同 GET。相同配置不 bump revision；revision 不一致 409 `revision_conflict` |
| POST | `/settings/models/test` | body `{sections?: [...], config?}`；不传 config 测当前生效配置。逐项返回 `{ok, latency_ms, detail, model, dim}`；单项超时不超过该组 `timeout_s` |
| POST | `/settings/models/reindex` | 202 启动后台重建（重嵌全部 chunk 并更新 `model_rev`）；进行中重复触发 409 `reindex_running` |
| GET | `/settings/models/reindex` | 重建状态 `{state: idle/running/done/failed, total, done, error}` |

可配置字段（默认值；来源标注 db/default）：

| 分组 | 字段 |
| --- | --- |
| `embed` | `base_url`(http://127.0.0.1:11434)、`model`(qwen3-embedding:0.6b)、`timeout_s`(15)、`batch_size`(32)、`dim`(1024，只读 Literal) |
| `rerank` | `enabled`(true)、`base_url`(http://127.0.0.1:8082)、`model`(展示用)、`timeout_s`(10)、`top_n`(8)、`candidate_k`(30) |
| `llm` | `base_url`(http://127.0.0.1:11434)、`model`(qwen2.5:14b-instruct-q4_K_M)、`temperature`(0.2，0–1)、`timeout_s`(30) |
| `ocr` | `enabled`(true)、`min_text_chars`(80)、`dpi`(300)、`engine`(rapidocr，只读 Literal) |
| `retrieval` | `dense_k`(40)、`lexical_k`(20)、`rrf_k`(60)、`final_k`(8) |

边界：

- `embed/rerank/llm.base_url` 只允许 loopback/私网（127.0.0.1、localhost、::1、10/8、172.16/12、192.168/16；非 IP 主机名按外部处理）。`FHK_ALLOW_EXTERNAL=true` 才放行公网，PUT/test 否则 400 `external_url_forbidden`。
- 连接测试失败不阻止保存；业务请求走 docs/05 第 12 节降级矩阵，不 500。
- 嵌入模型变更后旧向量不参与 dense（`chunk.model_rev` 过滤），重建完成前自动字面降级并标 `embedding_stale`；`GET /settings/models` 的 `embed_stale_chunks > 0` 提示需重建。
- 4.1 里的 `GET/PATCH /settings`（模型、通知、隐私开关）由本节的 `/settings/models` 系列替代；通知与隐私开关仍未实装。

## 5. 一致性与并发

| 场景 | 机制 |
| --- | --- |
| 同一文档并发重跑 | 没有重跑入口；并发上传同 `sha256` 由 `doc_sha_uq` 唯一索引兜底，第二个请求 200 `duplicate=true` |
| 提醒重复投递 | `occurrence(reminder_id, due_at)` 唯一 + sweep 内单条 `UPDATE ... WHERE status='pending'`，不重复认领同一行 |
| 上传重试 | 只靠 `sha256` 去重，没有 `Idempotency-Key` 窗口 |
| 删除与检索并发 | 删除是硬删（`document` 级联 `page/block/chunk/lab_result`），不是先置 `deleted_at`；检索 `JOIN document` 过滤 `deleted_at IS NULL` 只对历史遗留软删记录有意义 |
| 会话并发写 | 未做串行化（无 advisory lock）；同一 `conversation_id` 的并发写入可能交错，单用户场景未处理 |

M5 决策：前四行按实装收敛（文档已修改（和代码对齐））；会话串行化文档保持不变（待修改代码）。提醒的 `FOR UPDATE SKIP LOCKED` 只在多 worker 下有意义，v1 单进程不需要。

## 6. 备份与恢复

- 每日 `pg_dump -Fc` + 附件 `rsync`，保留 7 日增量 + 4 周完整。
- 恢复演练：`scripts/restore_check.sh` 在临时库导入最新 dump，校验行数与 chunk 抽查向量维度。
- 导出包格式：`export.zip` = `manifest.json`（版本、时间、成员列表）+ `data/*.parquet`（结构化）+ `files/`（原件）。导出默认加密（用户设密码）。

## 7. 验收

- `alembic upgrade head` 在空库与"上一版本库"上均成功，`downgrade` 可回退一版。
- 20 万 chunk 上执行 05 文的 dense SQL，P95 < 300ms（含 `iterative_scan`）。
- 上传同一文件两次，第二次返回 `duplicate=true` 且库中只有一条。
- 删除文档后，`chunk`、`lab_result`、`message_citation` 中不再有该文档可检索的行，审计日志有记录。

M5 验收状态：`alembic upgrade head` 与 `downgrade -1` 在 macmini 上已通过（0006）；重复上传返回 200/`duplicate=true` 已测；删除后 `chunk`/`lab_result` 级联清空且 `audit_log` 有 `document.delete`，但 `message_citation` 表不存在（引用未落库），该项无法按原文验收；20 万 chunk 的 P95 < 300ms **未压测**，当前数据量在千级。
