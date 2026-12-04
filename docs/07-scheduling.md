# 定时提醒

状态：v0.1
上游：[01-requirements.md](01-requirements.md) FR-18..FR-20、[03-architecture.md](03-architecture.md) ADR-07
相关：[06-data-model-and-api.md](06-data-model-and-api.md) 第 2.5 节、[02-community-research.md](02-community-research.md) 第 3.11 节

## 1. 范围

必须支持：吃药、复查、体检、疫苗、自定义五类；用户手动创建；agent 从文档中建议；站内与浏览器通知；完成/跳过/顺延。

明确不做：替用户决定剂量；替其他成员接收或确认；短信/微信通道（需要外部服务与资质）；跨家庭共享提醒。

## 2. 核心模型

三张表，职责不重叠：

| 表 | 是什么 | 谁写 |
| --- | --- | --- |
| `reminder` | **规则**：RRULE + 起始时间 + 时区 + 来源 | 用户 / agent 建议被采纳后 |
| `occurrence` | **某一次**：`due_at` + 状态 | 展开任务 |
| `delivery` | **投递记录**：渠道、时间、已读 | 投递器 |

关键不变式：

1. `occurrence(reminder_id, due_at)` 唯一 —— 同一次绝不重复生成。
2. 只有 `status='active'` 的规则才展开。
3. agent 生成的建议初始为 `status='proposed'`，**不展开、不投递**，直到用户确认。
4. 删除规则级联删除 occurrence 与 delivery；文档删除先进 7 天回收站，期间派生提醒保留（恢复文档后仍可用）；**彻底删除**时才删掉 `source_document_id` 指向它的提醒（含 occurrence/delivery），用户手建的提醒不受影响。

## 3. RRULE 语义

存 RFC 5545 的 RRULE 字符串，但不存 `TZID` 参数（时区单独一列，避免解析歧义）。展开在应用层用 `dateutil.rrule`，`dtstart` 为带时区的本地时间。

常用写法：

| 场景 | RRULE |
| --- | --- |
| 每天 7:30，共 14 天 | `FREQ=DAILY;COUNT=14`（`dtstart=2026-12-01T07:30+08:00`） |
| 每天 7:30 与 19:30 | `FREQ=DAILY;BYHOUR=7,19;BYMINUTE=30`（单日 ≤ 4 次） |
| 隔日一次 | `FREQ=DAILY;INTERVAL=2` |
| 每周一三五 8:00 | `FREQ=WEEKLY;BYDAY=MO,WE,FR` |
| 每月第一个周一 | `FREQ=MONTHLY;BYDAY=1MO` |
| 每 3 个月 15 号 | `FREQ=MONTHLY;INTERVAL=3;BYMONTHDAY=15` |
| 每年体检（生日月） | `FREQ=YEARLY;BYMONTH=5;BYMONTHDAY=12` |

规则约束（创建时校验，不合法直接 400）：

- 必须有 `FREQ`；`INTERVAL` ∈ [1, 365]；`COUNT` ≤ 1000 或 `UNTIL` 必填其一（防止无限规则）。
- 单日展开次数 ≤ 4。
- `dtstart` 必须在未来 24 小时内或过去 30 天内（补录场景）。

边界行为：

| 情况 | 行为 |
| --- | --- |
| `BYMONTHDAY=31` 遇到 2 月 | 该月跳过（RRULE 默认语义），不挪到 28 日 |
| 2 月 29 日的年度规则 | 只在闰年触发；界面上创建时提示 |
| 时区变更（用户搬家） | 规则保留原 `timezone`，提示"时区已变，是否按新时区重算"，不静默改 |
| 夏令时 | 中国无 DST，但实现必须按 IANA 时区展开（`zoneinfo`），不手写 +8 偏移 |

## 4. 展开（materialize）

```
每 6 小时（或规则变更时立即）：
  for each active reminder:
    horizon = now + 60 天
    existing = 该规则在 [now-1d, horizon] 的 due_at 集合
    for t in rrule.between(now-1d, horizon):
      if t not in existing: INSERT occurrence(due_at=t)
    # 幂等：ON CONFLICT (reminder_id, due_at) DO NOTHING
```

- 保留 60 天窗口：足够覆盖用户"看看未来几次"的需求，也避免一次生成上千行。
- 过去 1 天也展开：用于补发"刚刚错过"的提醒。
- 规则修改（改时间/频率）→ 删除 `due_at > now()` 且 `status='pending'` 的旧 occurrence，再按新规则展开；已发送的历史不动。
- `rrule_end` / `COUNT` 用尽 → 规则自动 `status='ended'`。

## 5. 派发

worker 每 30 秒一轮，两段 SQL：

```sql
-- 1) 把到期的 snoozed 翻回 pending
UPDATE occurrence SET status='pending', snooze_until=NULL
WHERE status='snoozed' AND snooze_until <= now();

-- 2) 认领到期项
WITH due AS (
  SELECT o.id FROM occurrence o
  JOIN reminder r ON r.id = o.reminder_id
  WHERE o.status='pending' AND o.due_at <= now()
    AND r.status='active'
  ORDER BY o.due_at
  LIMIT 50
  FOR UPDATE OF o SKIP LOCKED
)
UPDATE occurrence o SET status='sent'
FROM due WHERE o.id = due.id
RETURNING o.id, o.reminder_id, o.due_at;
```

拿到 id 后再写 `delivery` 并推送。为什么先标 `sent` 再推：避免推送慢导致同一批被另一个 worker 重复认领；推送失败则回写 `pending` 并 `attempts += 1`。

重试：1 分钟、5 分钟、15 分钟共 3 次；仍失败 → `status='failed'`，站内留一条"提醒发送失败"，不再重试。

### 5.1 错过处理

`due_at < now() - 6h` 且仍 `pending` → 标 `missed`，不逐条补发。改为一条汇总：

> 有 3 条提醒未处理：优甲乐（昨天 7:30）、甲功复查（3 天前）、体检预约（1 周前）

汇总每天最多一条，避免消息轰炸。

### 5.2 静默时段

- 默认 22:30–07:00 不推送非关键提醒，`due_at` 落在静默段内则顺延到 07:00 并标记 `delayed`。
- 用药类可在创建时勾选"关键提醒，不受静默限制"（例如抗生素必须按点服）。
- 静默只在推送层生效，`occurrence` 时间不变，保证用户查看时看到的是"原定时间"。

## 6. 通知

| 渠道 | 实现 | 版本 |
| --- | --- | --- |
| 站内 | `delivery(channel='inapp')` + 前端轮询 `/occurrences?status=sent`（或 SSE） | M1 |
| 浏览器 | Web Push（VAPID），需 HTTPS 或 localhost；权限被拒则回退站内 | M2 |
| 邮件 | SMTP，可选配置 | M3 |

通知内容模板（固定，不交给模型自由生成）：

```
[用药] 优甲乐 50μg
时间：今天 07:30
来源：出院小结 第 2 页（可点开）
[完成] [顺延 1 小时] [跳过本次]
```

## 7. 用户操作

| 操作 | 语义 | 副作用 |
| --- | --- | --- |
| 完成 | 本次已做 | `status='done'`，记 `done_at` |
| 跳过本次 | 这次不做，下次照旧 | `status='skipped'` |
| 顺延 | 1 小时后或明天同一时间 | `status='snoozed'` + `snooze_until`；顺延次数 ≤ 3，超过提示"是否调整规则" |
| 暂停规则 | 全部停 | `reminder.status='paused'`，删除未来 pending |
| 结束规则 | 永久停 | `status='ended'` |

不允许"完成"未来时间的 occurrence；不允许对 `sent` 之前的项做"跳过"（无意义）。

## 8. agent 建议提醒

### 8.1 来源

只在三类文档上抽取：`discharge_summary`（出院医嘱）、`outpatient_note`（处理意见）、`prescription`（用法用量）。

抽取输出：

```json
{
  "kind": "followup",
  "title": "复查甲功",
  "detail": "出院医嘱：4 周后复查甲功",
  "rrule": "FREQ=DAILY;COUNT=1",
  "dtstart": "2026-09-01T09:00:00+08:00",
  "source_document_id": "doc_01H...",
  "source_page": 2,
  "quote": "建议 4 周后复查甲功",
  "confidence": 0.88
}
```

### 8.2 规则

1. **只建议，不激活**。`status='proposed'`，首页出现"N 条待确认提醒"。
2. 必须带 `source_document_id + source_page + quote`；缺任一项不生成。
3. 相对时间（"4 周后"）以 `doc_date` 为基准，不是解析日期；文档日期缺失则不生成。
4. 用药类只抽"药名 + 频次 + 疗程"，**不抽剂量作为提醒内容**（剂量展示走 `medication` 表，且标注"以医嘱为准"）。
5. 与已有 active 规则冲突（同成员、同药、时间重叠）→ 不自动创建，界面提示"已有相似提醒，是否合并"。
6. 同一文档重复解析不产生重复建议：以 `(source_document_id, source_page, normalized_title)` 去重。

### 8.3 确认流程

```
建议列表 → 用户点"确认"（可改时间/频次）→ status='active' → 立即展开 → 投递
         → 用户点"忽略" → status='ended'，记 audit
```

## 9. 测试

| 用例 | 断言 |
| --- | --- |
| 每日 ×14 天 | 展开正好 14 条，最后一条 `dtstart+13d` |
| 月末规则 `BYMONTHDAY=31` | 2/4/6/9/11 月无 occurrence |
| 闰年 `FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=29` | 非闰年 0 条，2028 年 1 条 |
| 两个 worker 并发认领 | 同一 occurrence 只被处理一次（`SKIP LOCKED`） |
| 推送失败 3 次 | `delivery` 有 3 条失败记录，`occurrence.status='failed'` |
| 服务停机 2 天后重启 | 过期项标 `missed`，汇总消息 1 条 |
| 规则改时间 | 未来 pending 被替换，历史 sent 保留 |
| 时区从 `Asia/Shanghai` 改为 `America/New_York` | 不静默重算，返回提示 |

所有测试用注入的 `now()`（假时钟），禁止 `sleep`。

## 10. 指标

| 指标 | 用途 |
| --- | --- |
| 送达率 = 成功 delivery / 应投递 occurrence | 发现通道问题 |
| 完成率 = done / sent | 判断规则是否合理 |
| 顺延率 > 30% | 时间点设置不合理，提示用户改规则 |
| 建议采纳率 | 评估 agent 抽取质量 |
| 建议误报率（用户点"忽略"且理由是"识别错误"） | 高于 20% 需收紧阈值 |

## 12. M2 实装差异

本轮只实现"确定性可验收"的部分，其余如实登记：

| 规格 | 实装 | 差异与代价 |
| --- | --- | --- |
| RRULE 存 RFC5545 + 独立 `timezone` | 完成 | 用 `dateutil.rrule` 解析；拒绝无 `COUNT/UNTIL` 的无限规则，`INTERVAL` 限 1–365，同一天 >4 次拒绝 |
| 展开窗口 `now-1d ~ now+60d`，幂等 | 完成 | `UNIQUE(reminder_id,due_at)` + 先查已有再插；单次最多补 400 条 |
| 常驻调度 / 认领 `FOR UPDATE SKIP LOCKED` | 完成（M6） | `app/jobs/worker.py` 每 30s 对全部家庭 sweep；读写接口仍保留一次 sweep 兜底。调度仍不是每 30s 精确认领 occurrence，而是"展开 + 标 sent"一体，够单机使用 |
| 到期 6h 未处理 → missed | 完成 | sweep 里先标 `missed`，列表显示"已错过"，不做汇总卡片 |
| 静默 22:30–07:00 | 未做 | 站内铃铛没有独立推送通道，静默等于漏看；等 Web Push 再启用 |
| 完成 / 跳过 / 顺延 ≤3 次 | 部分 | 三个动作都实现；顺延没有次数上限（`occurrence` 无 `snooze_count`），先不拦 |
| 规则修改只重算未来 pending | 完成 | 删除 `due_at >= now` 的 pending 后重新展开，历史与已完成不动 |
| 浏览器通知（Web Push） | 未做 | 缺 VAPID / Service Worker / HTTPS；用顶部铃铛 60s 轮询替代 |
| agent 建议提醒 + 冲突检测 | 未做 | 没有 LLM 读出院小结/处方；`source='agent'`、`status='proposed'` 与 `source_document_id/source_page` 字段已留 |
| 删除文档 → 派生提醒 | 完成（M5） | 软删除期间保留提醒；`purge` 时先删 `source_document_id` 指向该文档的提醒，再删文档；用户手建提醒保留 |

测试覆盖（`tests/integration/test_reminders.py`）：

- 建规则 → 展开出未来触发点 → 到点进通知流且未读数为 1；
- 完成 / 顺延后未读数归零，顺延项状态为 `snoozed`；
- 无 `COUNT` 的规则返回 `bad_rrule` 400；
- 暂停后不再产生新投递。

未覆盖：跨时区、夏令时、`BYDAY` 组合、missed 汇总——这些要么没有第二个时区，要么需要常驻调度才有意义。

M5 删除语义修正（决策：代码已实现）：原实现依赖 `ON DELETE SET NULL`，删文档后提醒仍在但来源为空，与 `docs/01` 验收第 10 条和 AGENTS 的"派生提醒一并真删"冲突。现在分两步：软删除进 7 天回收站时保留提醒（恢复后仍可用）；`purge_document` 彻底删除时先删 `source_document_id = 文档 id` 的提醒，再删文档。`tests/integration/test_reminders.py` 覆盖两种状态。`next_due` 也从 3 次改为 5 次，对齐 FR-18。

## 11. 验收

- 建"每天 7:30、共 14 天"，界面显示未来 5 次时间，与实际展开一致。
- 重启 api 与 worker 各一次，不重复投递、不丢失待投递项。
- agent 从出院小结抽出复查建议，未确认前 `/occurrences` 为空；确认后按时出现。
- 静默时段内的非关键提醒顺延到 07:00，用药关键提醒按时送达。

M6 验收状态：第 1 条已满足（`next_due` 5 次）；第 2 条有 worker，可验"重启 api 与 worker 各一次，不重复投递"；第 3 条（agent 建议）未实装，`/reminders/suggestions` 与 `proposed` 流程都不存在；第 4 条（静默时段）未实装。见第 12 节。
