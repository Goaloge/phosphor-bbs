# Events: actions and programs at set times

An **event** makes the BBS do something by itself: a built-in action (for example a backup or calling the uplinks) or your own program, at a time, at an interval or on a signal.

## In the panel (since 0.60.0)
Under Tools → **Ereignisse** there is a list with name, schedule, action and **the last run with its result**. "Jetzt" starts an event at once (also a disabled one, but never twice at the same time), next to it "Abschalten" (disable) and "Löschen" (delete). New events are added with the form below.

The column **Nächster Lauf** (next run) counts down and names day and time; **Was passiert** (what happens) explains each action or shows your program. The running BBS computes these times (it checks every 20 seconds, so a start can take that long after the countdown ends).

**Signals (semaphores, since 0.61.0).** Instead of a time or interval an event can wait for a signal (`"semaphore"`): a file in `data/semaphores`. When it is there, the event starts within 20 seconds and the file is deleted. The BBS sets `message.new`, `mail.new`, `mail.in`, `upload.new` and `user.new` itself (only if an active event waits for it); your own signals are files created by a script or by a menu item `semaphore:name`. Combine with `|` (or), `&` (and), `!` (not) and parentheses, e.g. `message.new|mail.new`.

**Built-in actions** (no program of your own, `"action"` instead of `command`): `backup`, `cleanup`, `purge`, `massupload`, `poll` (call the uplinks; with `"address": "2:240/8001"` only one of them). Example: `{"name": "Night poll", "action": "poll", "every": 30}`. The fixed times in the settings for backup, maintenance, purge and mass upload still apply; do not enter a job in both places if it should run only once.

## More options (since 0.62.0)
- **Hourly:** `"hourly": 15` runs every hour at minute 15.
- **Several programs in a row:** `"command": [["{python}", "a.py"], ["{python}", "b.py"]]`, separated by `|` in the form. It stops at the first failure; `timeout` applies to each program.
- **Make up missed runs:** `"catch_up": true` with `at` or `hourly`. If the BBS was off at that time, the event runs once shortly after start.
- **Notice** (`"action": "notice", "text": "…"`): all callers see it at their next menu.
- **Warn and log off** (`"action": "logoff", "warn": 5`): at the set time everybody is warned and disconnected `warn` minutes later. Sysops (level 200 and up) stay. New calls are not blocked meanwhile.
- **AreaFix / FileFix** (`"action": "areafix", "address": "2:240/8001"`): puts a list request (`%LIST`) into the outbound.
- **Failures** are shown on the panel's overview.
- **Remove a signal:** menu item `semaphore:-name`.

## Posting a text file (since 0.63.0)
`{"name": "Rules", "action": "post", "area": "General", "file": "rules.txt", "subject": "Our rules", "at": "09:00", "days": [1]}` posts `textfiles/rules.txt` as a message of the sysop to the board (name or echo tag). On echo boards it goes out as well.

## File
`config/events.json`, edited in the panel under Werkzeuge → Ereignisse:

```json
[
  {"name": "Nightly", "at": "04:15", "command": ["{python}", "{dir}/scripts/night.py"]},
  {"name": "Weather", "every": 60, "command": ["{python}", "{dir}/scripts/weather.py"], "timeout": 60},
  {"name": "Weekend", "at": "20:00", "days": [6, 7], "command": ["/usr/local/bin/tournament"]}
]
```

| Field | Meaning |
|---|---|
| `name` | unique name (required) |
| `command` | your own program as an argument list, no shell; either `command` or `action` |
| `action` | built-in action: `backup`, `cleanup`, `purge`, `massupload`, `poll`, `areafix`, `filefix`, `notice`, `logoff` |
| `address` | only with `poll`: one uplink, empty = all |
| `at` | time `HH:MM` |
| `every` | interval in minutes (1 to 10080) |
| `hourly` | minute of the hour (0 to 59) |
| `semaphore` | signal to wait for; exactly one of `at`, `every`, `hourly` or `semaphore` |
| `catch_up` | `true` makes up a missed time |
| `text`, `warn` | text of the notice; warning time in minutes for the log-off |
| `days` | weekdays, 1 = Monday to 7 = Sunday |
| `timeout` | maximum run time in seconds, default 300 |
| `enabled` | `false` switches the entry off |

Placeholders in the command: `{python}` and `{dir}` (instance folder).

## Behaviour
- Programs start only while the BBS runs. Missed times are made up only with `catch_up`.
- With `every` the first run comes after one full interval.
- A still running event is not started a second time.
- After `timeout` the program is killed.
- The end of the output goes to `bbs.log`, start and result to the audit log.
- Changes to the file apply without restart. If it is faulty **no** event runs; the log says why.

## Security
The programs run with all rights of the BBS. Only add what you have checked. The environment is limited to `PATH`, `LANG`, `HOME` and `PHOSPHOR_DIR`.
