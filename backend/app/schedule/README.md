# app/schedule/

提醒规则的展开与投递。没有常驻 worker，调度由读写接口触发。

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | `validate_rrule` / `materialize` / `next_due` / `sweep` |

## 规则

- **校验**：只接受 `FREQ` 为 `DAILY/WEEKLY/MONTHLY/YEARLY`，必须带 `COUNT` 或 `UNTIL`；`INTERVAL` 1–365，同一天触发 >4 次直接拒绝。
- **展开**：窗口 `now-1d ~ now+60d`，单次最多补 400 条；已有 `due_at` 先查出来跳过，靠 `UNIQUE(reminder_id, due_at)` 兜底。
- **sweep**：先展开活跃规则 → 到点的 `snoozed` 回到 `pending` → 超过 6 小时的 `pending` 标 `missed` → 其余到期项认领为 `sent` 并写 `delivery(channel='inapp')`。
- **为什么懒**：这台机器没有常驻进程，起一个 APScheduler 只会多一个会挂的组件。代价是没人打开页面就不会"准时"投递，站内通知本来也需要用户在场。

## 改动时

- 新增字段先想迁移：`occurrence` 目前没有 `snooze_count`，所以顺延不设上限。
- 不要在 sweep 里做跨家庭扫描；入口固定传 `household_id`。
- 时间一律带时区；不要用 `datetime.now()` 的裸值比较 aware 的 `due_at`。
