# app/schedule

Reminder expansion and in-app delivery. There is no background worker; read and
write endpoints call `sweep`.

- `validate_rrule` accepts DAILY/WEEKLY/MONTHLY/YEARLY with COUNT or UNTIL,
  INTERVAL 1-365, and at most four triggers per day.
- `materialize` expands `now-1d .. now+60d` idempotently, capped at 400 rows per
  run, protected by `UNIQUE(reminder_id, due_at)`.
- `sweep` materializes active rules, returns due snoozes to pending, marks
  pending older than six hours as missed, then claims due rows as `sent` and
  writes an `inapp` delivery.

## Rules

- Scope every sweep to one household; never scan globally.
- Keep all datetimes timezone-aware.
- A new column needs a migration; do not assume `snooze_count` exists.
