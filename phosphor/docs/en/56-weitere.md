# Terminal, newscan, mass mail, top lists

## Terminal and theme

After the language question the BBS asks the terminal for ANSI and character set (UTF-8 or CP437). With no clear answer the selection appears, including ASCII (`detect_terminal` turns detection off). Callers switch themes in the profile with `D` among `themes`; `theme` is always included and the choice is stored. `ask_theme` also asks on connect. Own `menus.json` files need `set_theme`.

## New messages, ignoring, mass mail

- Message menu: `N` reads everything new, `K` quick scan, `B` selects areas. Own `menus.json` files need `msg_quickscan` and `msg_scan_areas`.
- Profile `X` hides messages and mail of a name, also in counts, QWK and POP3. You cannot ignore yourself or sysops. NNTP and the QWK network stay unfiltered.
- In the mailbox the sysop has `A` to mail everyone, optionally from a level. Locked and system accounts get nothing.

## Top lists, file list, chat hours, required polls

- Main menu `T`: most calls, messages, uploads and most downloaded files, visible areas only (`toplists`).
- File menu `L`: `FILES.ZIP` with one text file (CP437) per area and `FILES.TXT` with all visible files; not counted as a download (`file_list_get`).
- `page_hours` (e.g. `18:00-23:00`, may cross midnight) limits `/page`; the sysop is exempt.
- In the poll admin `P` + number makes a poll required: it must be answered after login (BBS menu only, not yet in the panel).
