# Themes, screens and own menus

## Customising themes

Your files in `instance/themes/<name>/` override the built-in theme; change only what you need.

| File | Purpose |
|---|---|
| `menus.json` | menus, hotkeys, actions, minimum level |
| `lang/de.json`, `lang/en.json` | all texts (edit in the panel under "Texte") |
| `screens/<name>.<language>.ans` | screens (welcome, goodbye, news, menu_<id>) |

**Own info pages:** the action `show:<name>` displays `screens/<name>.<language>.ans` (or `<name>.ans`) and waits for a key; `,nopause` skips the wait. The main menu already uses it for `R` = rules (`rules.de.ans`, `rules.en.ans`). Add `about`, `faq` or the story of your board the same way, one line in `menus.json` is enough. Names may contain letters, digits, `_` and `-`. `level` and `acs` work as on any item. A missing file gives the caller a message, not an error.

## Screen files

Name: `name[.language][.w<width>][.v<nr>].ans`
- **Language:** `welcome.de.ans` wins over `welcome.ans`; language beats width.
- **Random variants:** `welcome.v1.ans`, `welcome.v2.ans` …: one is picked at random, the file without `.v` included.
- **Width:** `welcome.w132.ans` is used from 132 columns. The largest fitting width wins, else the file without width. Combine as `welcome.de.w132.v2.ans`. The width comes from the terminal, else 80; users can override it (`G`).
- **Event screens:** `prelogin` (before login, no pause), `login1` to `login9` (after login in order, each with "press a key"), `sl<level>` (the highest up to the caller's level) and `birthday` (first call on the birthday; 29 February is celebrated on 28 February in other years). Plus `banner`, `welcome`, `news`, `goodbye`, `closed`, `menu_<id>` and anything used with `show:`.

## More menu features (`menus.json`)

- **Several actions:** `"action": "show:rules,nopause;goto:mail"` or `"actions": ["show:rules", "goto:mail"]`, up to 10. A `back`/`return` ends the chain and the menu.
- **On entry:** `"on_enter": "show:news"` runs once on each entry, not on redraw. With `;back` at the end the menu is left at once.
- **Gosub/return:** `gosub:<menu>` like `goto`, `return` like `back`; at most 16 levels, safe even with circles.
- **Start menu:** `start_menu` (default `main`), overridable per user; a missing menu falls back to `main`.
- **Check:** `python3 -m phosphor menucheck --dir instance` finds unknown actions, missing menus and texts, duplicate keys and empty menus; exit code 1 on problems.

## Own menus and ANSI pictures

- **In the browser:** tab "Menüs". Create a menu with an id (`a–z`, `0–9`, `_`), titles in both languages and items (key, text per language, actions, level, expression). Built-in menus can be changed and reset. Saved in the instance's `themes/<theme>/menus.json` and `lang/*.json`, the old file stays as `.bak`. No restart needed. `menucheck` runs before saving; new problems block it. A menu still referenced by `goto:` cannot be deleted.
- **ANSI file per menu:** `"screen": "mypic"` uses `screens/mypic.<language>.ans` as the **whole screen**. Items with `"x"` and `"y"` (from 1) are painted there, the selected one as a bar (`"hl"`, default `|17|15`; `"fg"`, `"width"`). Arrow keys jump to the next item in that direction. `"prompt_y"` sets the cursor row. UTF-8 or CP437, SAUCE ignored. Without ANSI or with "hotkeys only" the normal list appears.
- Normally the picture contains the item texts and the BBS paints only the selected one. With **`"art_labels": true`** the picture stays empty there and the BBS writes all visible items itself with `[K]` in front (`"keyfg"`), so languages and hidden items fit automatically.
- **Files:** upload (bytes unchanged, at most 64 KB) or create text files; names like `pic.de.w132.ans`. Symlinks are never read or overwritten.

Colour codes and placeholders are listed in the reference "configuration files and codes". Files are UTF-8 and are sent as UTF-8, CP437 or ASCII depending on the terminal.

## Page headers
Simple pages have a header screen (two lines) that can be changed in the ANSI editor. With ANSI it replaces the title line; without ANSI or without the screen the title line stays. The default theme and Gehirn ship all of them:

| Screen | Page |
| --- | --- |
| `head_toplists` | Hall of fame |
| `head_who` | Who is online |
| `head_callers` | Last callers |
| `head_userlist` | User list |
| `head_oneliners` | One-liners |
| `head_poll` | Polls |
| `head_profile` | My profile (view) |
| `head_nodelist` | Nodelist (the title line with the node count stays below) |
| `head_mail` | Private mail |
| `head_read` | Reading a message or mail (screens of 20 lines and more) |
| `term_top`, `term_bottom` | Frame around the browser terminal on the home page |
| `head_stats` | Statistics (days, messages, usage, year; the title line with the numbers stays below) |
| `head_sysinfo` | System information |
| `head_timebank` | Time bank |
| `head_help` | Manual |
| `head_gallery` | ANSI gallery (the page line stays below) |
| `head_sysop` | all pages in the sysop area (users, groups, areas, settings, nodes, statistics, backup, IP lists, plugins, FidoNet; the title line stays below) |
| `head_chat` | Chat |
| `head_doors` | Doors and games |
| `head_ranks` | Ranks and levels |
| `head_scan` | search for new messages (area choice, quick scan, QWK areas) |
| `head_messages`, `head_files`, `head_bbslist` | message, file and BBS lists (above the frame) |

There are also `bbs_detail` (card of a BBS entry) and `sysopchat_ring` and `sysopchat_split` (see Chat).

## Menu timers

A menu can act on its own when nobody presses a key for a while. On the menu in `menus.json`:

```json
"main": {"title": "menu.main.title",
         "timer": {"seconds": 60, "action": "show:tip,nopause"},
         "items": [ ... ]}
```

- `seconds`: 5 to 3600. `action`: any command of the menu command reference, several with `;`.
- The timer runs **once** per idle period and counts again after the next key.
- The idle limit (`idle_timeout`) still applies; a longer timer never fires.
- Timers do not run in "key + Enter" mode.
- `back` leaves the menu, `logout` hangs up.
- The panel's menu editor does not show the timer but keeps it when saving. `menucheck` checks it.

## Colour of the selection bar

The bar in menus, lists and the games list is white on blue by default. You can change it in three places; the **most specific** one wins:

1. **Item** in the menu: field "Bar" (`"hl"`), for example `|20|15`.
2. **Menu** in the menu editor: field "Colour of the selection bar" (`"bar"` in `menus.json`).
3. **BBS** under Settings → "Colour of the selection bar" (`bar_color` in the configuration) and the **theme** with the text key `"bar.color"` in `lang/en.json`. The BBS setting comes before the theme.

A value is a **name** (`blue`, `cyan`, `green`, `red`, `magenta`, `brown`, `gray`, `black`) or a **code** of background `|16`–`|23` and text `|00`–`|15`, for example `|20|14` (yellow on red). An invalid value is skipped; the next level applies then.

## Theme manager (since 0.70.0)
In the control panel under **Aussehen → Themes und Sprachen** (look → themes and languages; the panel is German):

- **+ Neues Theme** creates an empty theme (everything comes from `default`) or a copy of an existing one.
- **Bearbeiten** (edit) chooses which theme **menus**, **ANSI editor** and **texts** work on. Nothing changes for callers; the pages say which theme you are editing.
- **Aktivieren** makes it the BBS theme, **Anrufern anbieten** offers it to callers. Both apply after a restart.
- **Löschen** moves the theme to `data/trash/`. The active theme cannot be deleted.

## Your own languages (since 0.70.0)
On the same page: **+ Neue Sprache** with a code (e.g. `fr`), a name and the language missing texts come from (German or English).

1. Translate under **Texte**. Untranslated entries are marked “fehlt” (missing).
2. **Anbieten** (offer) on the themes page, then restart the BBS.

Own languages live in `lang/<code>.json` of the instance, apply to all themes and are part of the backup. ANSI art for a language is named as usual, e.g. `welcome.fr.ans`. The handbook itself stays German and English.

## Holiday screens

On holidays, the first call of the day shows the theme screen `holiday_<name>` after login and waits for a key. Only ANSI terminals see it; without the file nothing happens.

| Name | Day |
| --- | --- |
| `newyear` | 1 January |
| `valentine` | 14 February |
| `easter` | Easter Sunday and Monday |
| `mayday` | 1 May |
| `ascension` | Ascension Day |
| `whitsun` | Whit Sunday and Monday |
| `unity` | 3 October |
| `halloween` | 31 October |
| `advent1` to `advent4` | the four Sundays of Advent |
| `nicholas` | 6 December |
| `xmaseve` | 24 December |
| `xmas` | 25 and 26 December |
| `silvester` | 31 December |

The BBS calculates the moving days itself. If two fall on the same day (fourth Advent on Christmas Eve), both are shown.

**Own days** go into `holiday_days`, comma separated in the backend: `23.05 = birthday, 24.12-26.12 = festive`. Names use letters, digits and `_`; the screen is then `holiday_birthday.ans`. Ranges may cross New Year.

**Changing pictures:** the files are in the theme's `screens/` folder and can be edited in the ANSI editor, per language (`.de.ans`, `.en.ans`). **Switch off:** `holiday_screens`.
