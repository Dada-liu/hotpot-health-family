# schedule 包

提醒展开与站内投递。没有常驻 worker，读写接口触发 `sweep`。

- `validate_rrule`：只接受 DAILY/WEEKLY/MONTHLY/YEARLY，必须带 COUNT 或 UNTIL，INTERVAL 1–365，同一天最多 4 次。
- `materialize`：展开 `now-1d ~ now+60d`，幂等，单次上限 400 条，靠 `UNIQUE(reminder_id, due_at)` 兜底。
- `sweep`：先展开活跃规则，把到点的顺延项放回 pending，超过 6 小时的 pending 标 missed，再把到期项认领为 sent 并写 inapp delivery。

## 规则

- 每次 sweep 只处理一个家庭，不做全库扫描。
- 时间必须带时区。
- 新字段先写迁移；`snooze_count` 目前不存在，不要假设。
