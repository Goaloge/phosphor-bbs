# Setting up doors

Main menu `G`. Doors live in `config/doors.json` (`init` creates an example):

```json
[{"key": "G", "name": "Guess the number", "level": 10, "max_minutes": 15,
  "command": ["{python}", "-m", "phosphor.doors_examples.guess"]}]
```

- `command` is an argument list, not a shell. Placeholders: `{python}` `{node}` `{handle}` `{dir}` `{dropfile}` `{door32}`.
- Each start gets its own folder with **DOOR.SYS**, **DOOR32.SYS**, **CHAIN.TXT** and **DOOR.JSON** (user, node, time left, language, terminal), removed afterwards.
- **CHAIN.TXT** follows the WWIV layout with 32 lines for older games; commands can use `{chain}`. Not yet tried with a real game.
- `"socket": true` (macOS/Linux only, since 0.53.0) gives the program a **socket handle** instead of pipes, as Mystic does: the number is in `DOOR32.SYS` (line 2) and in the placeholder `{socket}`. Needed for Door32 programs that expect a handle, for example uMRC. Input passes through raw (Enter is CR). Use `"encoding": "cp437"` for ANSI programs.
- `"pty": true` (macOS/Linux) runs the program on a pseudo terminal, needed for curses programs. Without it pipes are used and the BBS echoes input (`"echo": false` turns that off).
- `"encoding": "cp437"` for classic ANSI doors.
- The program gets a minimal environment. It ends when the caller hangs up or time runs out.
- **Doors run with the rights of the BBS process**: only add programs you trust.

## Picture in the games menu

If the theme has `screens/doors_menu.ans` (also `.de`/`.en`), the BBS writes the game list into it: five lines from row 5 in columns 4 and 42, input on row 24. Without ANSI, below 80 × 24 or with more than ten games you get the plain list.

## On to other boards (outbound telnet)

In the menu editor add an item with the action `telnet:host:port`, for example `telnet:bbs.example.org:23`. Append `,utf8` if the far side speaks UTF-8; CP437 is assumed otherwise. Targets from the BBS list can be dialled with `D` (see there); internal addresses are blocked for that, whereas in a menu you may enter any target.

- The caller disconnects with Ctrl-] and is back on your board.
- The BBS disconnects after 10 minutes without input or when the caller's online time ends.
- Callers cannot type an address themselves.
- Telnet is unencrypted: whatever the caller types over there, passwords included, crosses the network in clear text.

**Moving to another machine:** the backup contains the folders below `doors/`. With a relative `dos_dir` (`doors/name`) a game runs after restoring without changes. DOSBox-X has to be installed there. Games outside the instance are not backed up.

## Order and visibility

In the control panel, **System → Doors** starts with the card "Order and visibility":

- **▲** and **▼** move a game up or down. The games appear in the BBS menu in exactly this order (in a theme picture from top to bottom, in columns of five).
- The games list is a menu ("doors" in the menu workshop): picture, places, keys and colours are set there. `"x"`, `"y"` and `"width"` in the door entry fix a game's place on the picture.
- "**show in menu**" hides a game without deleting it (`"hidden": true` in `doors.json`). Callers no longer see it; settings and game folder stay.
- A **key used twice** is marked red. Saving only works once every key appears once.

Then "Check & save". The change applies the next time the games menu opens.

## When a game is missing from the menu

System → Doors shows **Notes on the door menu** at the top: a key already taken, a missing fixed menu item (add one with `door:key` under “Menus”), more games than places on the picture, or a menu item for a door that does not exist. The notes appear when you open the page and after saving.

## Games on another server (RLogin, DoorParty)

System → Doors → **+ New door**, type **Another server (RLogin)**. The BBS runs no program here, it hands the caller over. For DoorParty you first need your own credentials: sign up on `bbs.throwbackbbs.com` and choose **apply for DoorParty!** in the main menu.

| Field | DoorParty |
|---|---|
| RLogin server / port | `dp.throwbackbbs.com` / `513` |
| System tag | from DoorParty, without square brackets |
| Game code | for example `bordello` or `lord`, empty for the menu |
| SSH tunnel: server / port | `dp.throwbackbbs.com` / `2022` |
| SSH user / password | from DoorParty |

- The tunnel needs the `asyncssh` package. On the first connection the BBS remembers the server's key (`config/rlogin_hostkey_…`); if it changes, it no longer connects. Delete the file only if the operator confirms the change.
- Every user gets their own fixed password on the game server, derived from `config/rlogin_secret`. Keep that file in your backups: without it the server will not recognise your users.
- The SSH password is stored in clear text in `config/doors.json`.
