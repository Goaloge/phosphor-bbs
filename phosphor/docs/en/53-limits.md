# Daily limits

`daily_minutes` (default 120), `daily_download_mb` and `daily_messages` (default unlimited) apply per user and day and can be overridden per user (`0` = unlimited). Sysops are exempt. A warning comes five minutes before the end. Time is booked at hang-up and checked at the next menu; during a long editor session the call ends only back in the menu.

## The three limits

| Setting | Meaning | Default |
|---|---|---|
| `daily_minutes` | minutes per day | 120 |
| `daily_download_mb` | download MB per day | unlimited |
| `daily_messages` | messages per day | unlimited |

## Exceptions and bonuses
- **One user:** panel → Benutzer. `0` means unlimited.
- **Group:** extra minutes and MB add up across groups.
- **Time bank:** users save unused minutes up to `timebank_max_minutes`.
- **Sysops** are exempt from all limits.

## Example
Everyone gets 60 minutes, regulars 30 more: `daily_minutes` 60, group `regulars` with 30 extra minutes, add the members.

## No idle limit

Sysop menu, edit user, `N`: this user is not disconnected after `idle_timeout`, only after 24 hours without input. Applies from their next login. The line stays occupied that long.

## Limits per security level (since 0.39.0)

Instead of one value for everyone, you set what each level may do in the panel under **"Benutzer & Bereiche" → "Stufen" (Users & areas → Levels)**, like Mystic's Security Level Editor. The table lives in `config/levels.json` and applies immediately, without a restart. If the file does not exist, nothing changes.

Per row: **From level**, name and the values minutes per day, download MB per day, messages per day, **calls per day**, ratio factor, start credit, largest time bank balance and start menu. A user gets the row with the **highest level that is at most their own**. An empty field means the general setting applies (the panel shows it in grey); `0` means unlimited.

The order of precedence is: **user** (value on the user record) over **level** over **general setting**; **group** extras are added on top. Sysops (200+) are exempt from all limits.

Example: new users (level 10) get 30 minutes and at most 2 calls a day, members (from 20) 120 minutes, regulars (from 50) 240 minutes and double upload factor:

```json
[
  {"level": 10, "name": "New", "calls_per_day": 2, "daily_minutes": 30},
  {"level": 20, "name": "Member", "daily_minutes": 120},
  {"level": 50, "name": "Regular", "daily_minutes": 240, "ratio_factor": 2}
]
```

A caller who has reached the call limit sees a message at the next call and is disconnected; the refused call does not count. The expiry after the probation period stays a general setting (`new_user_expire_days`, `new_user_expire_to`). If the file is broken it is ignored and the panel names the reason.
