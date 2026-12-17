# Events: programs at set times

The BBS can start your own programs: a script every night, an hourly fetch or a game's daily run.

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
| `command` | argument list, no shell (required) |
| `at` | time `HH:MM` |
| `every` | interval in minutes (1 to 10080); either `at` or `every` |
| `days` | weekdays, 1 = Monday to 7 = Sunday |
| `timeout` | maximum run time in seconds, default 300 |
| `enabled` | `false` switches the entry off |

Placeholders in the command: `{python}` and `{dir}` (instance folder).

## Behaviour
- Programs start only while the BBS runs. Missed times are **not** made up.
- With `every` the first run comes after one full interval.
- A still running event is not started a second time.
- After `timeout` the program is killed.
- The end of the output goes to `bbs.log`, start and result to the audit log.
- Changes to the file apply without restart. If it is faulty **no** event runs; the log says why.

## Security
The programs run with all rights of the BBS. Only add what you have checked. The environment is limited to `PATH`, `LANG`, `HOME` and `PHOSPHOR_DIR`.
