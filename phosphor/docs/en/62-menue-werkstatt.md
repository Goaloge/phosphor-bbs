# Menu workshop: build your own menu

Goal: a submenu "Playground" in the main menu with doors, top lists and an info page.

## How menus work
A menu is a list of items. Each has a **key**, a **text** and an **action**. `goto:name` opens another menu, `back` returns. All actions are in the menu command reference.

## In the panel
1. Menüs → new menu with id `play`, titles "Spielwiese" and "Playground".
2. Add items:

| Key | Text | Action |
|---|---|---|
| `G` | Doors | `doors` |
| `T` | Top lists | `toplists` |
| `I` | Info | `show:play` |
| `Q` | Back | `back` |

3. Save. Then add an item to menu `main` with a free key, e.g. `X`, and action `goto:play`.

## As a file
The same in `instance/themes/default/menus.json`. Texts for hand-written menus belong in `lang/de.json` and `lang/en.json`:

```json
{"play": {"title": "menu.play.title", "items": [
  {"key": "G", "text": "menu.play.doors", "action": "doors"},
  {"key": "Q", "text": "menu.play.back", "action": "back"}
]}}
```

## Check
```bash
python3 -m phosphor menucheck --dir instance
```

## Refine
- **For some only:** `level` or `acs` on the item.
- **Greeting on entry:** `on_enter` with `show:play,nopause`.
- **Several steps:** `show:rules,nopause;doors`.
- **Own picture:** draw it in the ANSI editor, set it as `screen` and give the items `x` and `y`.

## More options

- **Copy as new menu:** in an open menu the button creates a copy under a new id, with all items and texts. Handy to use a built-in menu as a template without changing it.
- **Colour of the selection bar** per menu (`"bar"`), and "Bar" per item (`"hl"`). The order of levels is described in the manual under "Themes".
- The menu check (`menucheck`) knows `bar` and reports an invalid value.

## Choosing functions, jumping between menus and Mystic codes (since 0.52.0)

- **Pick a function:** at every menu item **"Aktion wählen …"** opens a list of all functions of the BBS, by group and with a description. There is a search (name, description or Mystic code). Actions with a parameter ask for it: with `goto` and `gosub` you choose the target menu from your own menus. With the "append" tick the action is added to the existing ones (separated by `;`).
- **Jump between menus:** `goto:menu` (Mystic: `GO`) opens a menu, `gosub:menu` (`GS`) too, and `back` (`GR`) returns. The key letter, for example for files, is only the key on the menu item: `F` with the action `file_areas` jumps straight into the file areas, `F` with `goto:files` opens the files menu.
- **Start a game directly:** `door:KEY` starts a door without the list, with the same rights as in the list. The key is shown under "Doors".
- **Mystic codes:** instead of the name you may write the code, lowercase too: `GO:main`, `FA`, `MN;MQ`. The mapping to the nearest action of the BBS:

| Code | Action | Code | Action |
|---|---|---|---|
| `GO` | goto | `MA`, `MR` | msg_areas |
| `GS` | gosub | `MC` | mail |
| `GR` | back | `MS` | msg_search |
| `GH`, `GI` | logout | `MN` | msg_newscan |
| `GD`, `GV` | show | `MQ` | msg_quickscan |
| `GL` | callers | `MD` | msg_pointers |
| `GU` | userlist | `MZ` | msg_scan_areas |
| `GN` | oneliners | `MW` | email_send |
| `GP`, `NC` | chat | `ML` | nodelist |
| `G?` | help_manual | `OD`, `OU`, `OS` | qwk_download, qwk_upload, qwk_areas |
| `GA` | gallery | `NS` | node_msg |
| `GE` | edit_profile | `NW` | who |
| `BL`, `BS`, `BA` | bbslist | `TD`, `TW` | timebank |
| `IT` | telnet | `VV`, `VN`, `VR` | poll |
| `FA`, `FL` | file_areas | `VA`, `VD` | adm_polls |
| `FN` | file_newscan | `FD`, `QL` | file_queue |
| `FS` | file_search | `F1` | file_massupload |
| `FF` | file_master | `UF`, `XV`, `AE` | twit_list, verify_email, edit_signature |

There are no codes for scripts (MPL, Python) and DOSXTRN; Mystic's semaphore command `!C` is `semaphore:name` here (delete with `semaphore:-name`, there is no check command). Doors start with `door:KEY`.

## The games list is a menu

The list under `[G]` Doors is a menu like any other: **doors** (built in) appears in the list of menus. There you set:

- **ANSI file:** `doors_menu` (default). "Arrange on the picture …" shows the picture and the places of the games.
- **Insert the caller's games:** the doors the caller may see (level, groups, not hidden) appear as menu items with their key and `door:key` as the action. New doors show up by themselves.
- **Columns, first row, rows per column, width:** they give the places, default 4 and 42, from row 5, five rows, width 34. In the arrange window the places are drawn as yellow dashed boxes. More games than places appear in the list without a picture.
- **Every game as an item of its own:** the button **Insert all games as items** (below the item list) turns every door of the door administration into an ordinary menu item (key, text, `door:key`, level, access expression, place on the picture). You can rename them, give them other keys, move them with "Arrange on the picture …" or delete them. Afterwards "Insert the caller's games" is off; you add new doors as items yourself (the button only adds missing ones). Hidden doors and group restrictions are not copied: a door the caller may not start says there is none when chosen.
- **A place of its own for a game:** set `"x"`, `"y"` (and `"width"`) on the door in `doors.json`; it then sits there instead of at the next free place.
- **More items:** you can add your own items to the menu (for example "Back" with key Q and action `back`, or `goto:...`); they come below the games. A game with the same key as a fixed item gives way to it.

Without an ANSI file the BBS draws the games as a list. With a theme of your own, copy the menu "doors" into your theme and change it there; without one the built-in menu applies.

## Arranging items on the picture

If a menu has an ANSI file, **Arrange on the picture …** (below the item list) opens the picture with all items of the menu:

- Choose an item on the left (● = already has a position, ○ = none yet), then click on the picture: the item goes there.
- A box on the picture can be **dragged**. "Narrower" and "Wider" change the width, "Take off the picture" detaches the item.
- **Apply** puts column and row (x, y, from 1) into the items of the editor. Nothing is saved until you press "Save" in the editor.

To add a new item (for example "MRC chat" with the action `door:C`): "+ Item", enter key, text and action, then drop it on a free spot of the picture. Without an ANSI file the list the BBS draws itself stays.

## Colours and keys

- **Key (hotkey):** the "Taste" field of the menu item, one character. You may assign any key, digits and symbols too.
- **Colour of an item:** "Farbe" at the menu item, for example `|07` or `|14`.
- **Colour of the selection bar:** for everyone in **Einstellungen → Farbe des Auswahlbalkens** (`bar_color`), for one menu in the menu editor, for one item in the "Balken" field. Every caller can change it in their profile (action `set_bar_color`); their choice wins.

## Questions, conditions, login and logoff (since 0.65.0)

Every command in a chain may start with a **condition** in square brackets: `[s20]`, `[g:vips]`, `[h18-23]`, and after a question `[y]` (yes) or `[!y]` (no). Sysops are not exempt.

| Command | Effect |
|---|---|
| `ask:Question` (Mystic `-Y`) | yes/no, Enter means yes |
| `askno:Question` (`-N`) | yes/no, Enter means no |
| `askpw:secret,Question` | the right password counts as yes (stored in plain text in `menus.json`) |
| `break` (`-B`) | stop the chain |
| `text:Line` (`GT`) | print text |
| `pause` | wait for a key |
| `callers:20` | the last 20 callers |

A question must not contain `;`, which separates the commands.

**Two menus run by themselves** once you create them (**Menus → new menu**):
- `login`: after sign-in, before the start menu.
- `logoff`: when the caller chooses `logout`. Not on time-outs or dropped connections.

They need no items, only the on-enter chain (at most 10 commands). Example:

- `login`: `callers;msg_newscan`
- `logoff`: `ask:Show other boards?;[y]bbslist`

The start menu, or the logoff, follows by itself.

## Access, global items, after each item (since 0.66.0)

- **Access: level / expression** protects the whole menu, also against `goto`. The `main` menu must not be protected.
- **Fallback menu:** shown instead when access is missing. Without one the caller stays where they are.
- **Global items:** create a menu with the id `global` (for example “Who is online”, “Help”) and tick “show global items” in the menus that should have them. A menu's own key wins.
- **Run after each item:** a command chain that runs after an item of the menu was executed (not after “back”). Conditions such as `[s200]` work here too.

## Wiring arrow keys and fixed boards (since 0.67.0)

**Arrow keys (grid):** every menu item has an “arrow keys” field in the editor. It says which key leads from the highlighted item to which other one, for example `up=A down=C right=E`. Available: `up`, `down`, `left`, `right`, `home`, `end`, `pgup`, `pgdn`, `tab` and `esc`; the right side is the menu key of the target item. Keys without an entry behave as before. Lightbar only.

| Command | Effect |
|---|---|
| `msg_board:tag` | opens exactly this board |
| `msg_post:tag,Subject` | writes to this board; without a subject it is asked |

The board's read and write permissions still apply.

## Statistics menu (since 0.68.0)

| Command | Shows |
|---|---|
| `callers:20` | the last callers |
| `userlist` | the user list |
| `usage:30` | calls by hour, as bars |
| `daystats:14` | calls, messages and new users per day |
| `msgstats:30` | message volume per board |
| `yearstats:2026` | one year, month by month |
| `sysinfo` | name, sysop, software, uptime, numbers |
| `levels` | the levels from the level editor, yours marked |
| `toplists` | all top lists; single ones `toplists:calls`, `:messages`, `:uploads`, `:files`, `:downloads`, `:percall` (messages per call) |
| `lastuploads:100` | the latest uploads |
| `file_list_get` | file list to download |

Only what this board has stored is counted; boards and files only as far as the caller may see them. For a statistics menu create a menu (for example `stats`), give each item one of these commands and link it with `goto:stats`. Show old statistics from another system as a display file with `show:name`.

## Leaving a menu
**ESC** returns from any submenu to the previous one. It does nothing in the first menu. An item with the action `back` (for example on Q) is still worthwhile, and is required in command-line mode (type a command and press Enter).

## Hotkey colour

When the BBS draws the labels, **Tastenfarbe** (key colour) sets the colour of `[K]` (for example `|12` for bright red) and **Farbe** that of the text. Without it the key is yellow. New entries take over the colours of the existing ones.

## Brackets and colours of the hotkey

In the menu editor, **Aussehen der Taste** (look of the key) sets how the key appears before the text. `%K` is the key: `[%K]`, `(%K)`, `<%K>`, `%K)` or with colours `|08[|12%K|08]`. The template applies to the whole menu, with or without an ANSI picture.
