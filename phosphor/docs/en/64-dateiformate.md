# Reference: menus.json, doors.json, codes

## menus.json: menu

| Field | Meaning |
|---|---|
| `title` | key of the title text in `lang/*.json` |
| `items` | list of menu items |
| `on_enter` | commands run once on every entry |
| `timer` | `{"seconds": 60, "action": "..."}`: runs after an idle period |
| `screen` | ANSI picture from `screens/` instead of the text list |
| `art_labels` | `true`: the BBS writes the items onto the picture |
| `prompt_y` | row (1 to 255) for the cursor |

## menus.json: menu item

| Field | Meaning |
|---|---|
| `key` | hotkey (required) |
| `text` | key of the text in `lang/*.json` |
| `action` / `actions` | one or more commands, see the menu command reference (required) |
| `level` | minimum level |
| `acs` | additional access expression |
| `x`, `y` | position on the ANSI picture (always both) |
| `width` | width of the bar |
| `fg`, `hl`, `keyfg` | normal, selected and key colour |

## doors.json: one entry per door

| Field | Meaning |
|---|---|
| `key` | hotkey, letters and digits only (required) |
| `name` | displayed name (required) |
| `command` | argument list (required unless DOS) |
| `type` | `dos` for DOS doors |
| `dos_dir`, `dos_command` | game folder and start command (required for DOS). Preferably relative to the instance, e.g. `doors/lord` |
| `dosbox` | path to DOSBox-X, empty = search |
| `window` | show the DOSBox window |
| `cwd` | working directory |
| `pty` | pseudo terminal (macOS/Linux) |
| `echo` | echo the input |
| `encoding` | `utf8` (default) or `cp437` (default for DOS) |
| `level`, `acs`, `groups` | who sees the door |
| `max_minutes` | maximum duration per run |
| `single` | one caller at a time |

A faulty entry is skipped and reported in the log.

## Colour codes

| Code | Effect |
|---|---|
| `\|00` to `\|07` | foreground: black, blue, green, cyan, red, magenta, brown, light grey |
| `\|08` to `\|15` | bright: dark grey, light blue, light green, light cyan, light red, light magenta, yellow, white |
| `\|16` to `\|23` | background in the order of 00 to 07 |
| `\|CL` | clear screen |
| `\|RS` | reset colours |
| `\|CR` | new line |
| `\|PI` | the character `\|` itself |

## Placeholders in texts and screens

| Code | Content |
|---|---|
| `\|UN` | caller's handle |
| `\|RN` | real name |
| `\|SL` | level |
| `\|LC` | number of calls |
| `\|TL` | minutes left (`--` = unlimited) |
| `\|BN` | BBS name |
| `\|BL` | BBS location (`bbs_location`) |
| `\|SY` | sysop name |
| `\|ND` | node |
| `\|OL` | callers online |
| `\|UC` | number of users |
| `\|DT`, `\|TM` | date and time |
