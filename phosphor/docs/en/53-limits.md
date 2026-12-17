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
