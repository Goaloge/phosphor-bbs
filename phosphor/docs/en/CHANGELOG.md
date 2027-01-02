# Changes by version

## 1.0.60 (2027-01-02)
- Message list: scrolling per column again (subject, from, to), with more space between them; fixes 1.0.59

## 1.0.59 (2027-01-02)
- Message list: in the selected line subject, sender and recipient scroll together; the divider is gone again

## 1.0.58 (2027-01-02)
- Message list: a divider between subject and sender so the scrolling text stands apart

## 1.0.57 (2027-01-02)
- Message list: replies carry "Re:"
- Message list: columns From and To, long entries scroll
- The sign for unread messages can be set in the backend

## 1.0.56 (2027-01-02)
- Backend, texts: the call-out texts now have a group name
- Area descriptions: AreaFix status replies ("....... already linked") are no longer taken as a description

## 1.0.55 (2027-01-02)
- Calling another BBS: the question no longer wraps in the middle of a word

## 1.0.54 (2027-01-02)
- Call-out screen at log off (command `dialout` in the `logoff` menu): call a BBS from the list, hang up or go back

## 1.0.53 (2027-01-02)
- Logged-in users are told when someone else logs on
- Lists: Right/Left scroll page by page (open with Enter, back with Q or Esc)

## 1.0.52 (2027-01-02)
- Lists: long names and texts scroll on the selected row, elsewhere they are shortened cleanly
- Nodelist search: every hit shows its network
- Area lists: five digit counters no longer shift the row

## 1.0.51 (2027-01-01)
- File descriptions from TIC: DOS text art is read correctly, lines are kept, FILE_ID.DIZ from the archive wins
- Lists: long key lines wrap, no more blinking cursor

## 1.0.50 (2027-01-01)
- Advertisement: upload the ANSI picture right in the control panel

## 1.0.49 (2027-01-01)
- Control panel: long names in tick lists stay readable, the advertisement page is tidied, the text field no longer wraps text art

## 1.0.48 (2027-01-01)
- Advertisement: optional ANSI picture, with a separate list of boards that receive it

## 1.0.47 (2027-01-01)

- **Fixed:** in the backend, “Texts” now shows all texts under “All areas”, not just the first 300. Every area in the drop-down has a readable name (e.g. “Area list & dividers”).

## 1.0.46 (2027-01-01)

- **Fixed:** the search help in the nodelist browser wrapped; with several lists the title now shows how many.

## 1.0.45 (2027-01-01)

- **New:** the nodelist browser pages through all hits and explains the search, including wildcards.

## 1.0.44 (2027-01-01)

- **New:** nodelists named after their network (e.g. `CNET.z01`, `FSXNET.Z01`, `MICRONET.001`) arriving by TIC are imported automatically.

## 1.0.43 (2027-01-01)

- **Fixed:** the TIC sorting added in 1.0.42 did not take effect after a call.

## 1.0.42 (2027-01-01)

- **Fixed:** when a hub sends files of several networks in one session, those of the other networks were rejected as “unknown node”. They now reach the right network.
- **Fixed:** lists from MBSE hubs (e.g. AgoraNet): file areas were missing from the selection, and the group name showed up as an area.

## 1.0.41 (2027-01-01)

- **Fixed:** parts of the frame of the “Network addresses” box were grey.
- **Fixed:** the picture gallery lost colours that ran over several lines.

## 1.0.40 (2026-12-31)

- **New:** the network address box can be designed in the ANSI editor and switched off by the sysop or the caller. Real names are always written out.

## 1.0.39 (2026-12-31)

- **New:** the message menu shows your address (name@number) for each network.
- **New:** a line `[ANSI]` in a board message puts an ANSI picture there (sysops; users via a setting).
- **Fixed:** the “Boards” and “Files” pages showed “null” above the save button.

## 1.0.38 (2026-12-31)

- **New:** every network has its own “Network enabled” switch. Every network card has a “Name of the network” field and is titled with what you enter; the BinkP ports moved to “For all networks”.
- **New:** AreaFix and FileFix have a command drop-down instead of single buttons, including `%ALL`, `%-ALL`, `%HELP` and for files `%RESEND`, `%PAUSE`, `%RESUME`.

## 1.0.37 (2026-12-31)

- **Fixed:** area lists from hpt/htick hubs (e.g. fsxNet) are read; areas marked as linked show up as ordered in the picker.

## 1.0.36 (2026-12-31)

- **Removed:** requesting days back for file areas (FileFix); hubs do not support the command.

## 1.0.35 (2026-12-31)

- **Fixed:** the editor header shows subject and recipient when writing netmail, Internet e-mail and broadcasts.

## 1.0.34 (2026-12-31)

- **Fixed:** when a hub sends the message and file area lists in one reply (BBBS), they are read separately; the file list no longer overwrites board descriptions.

## 1.0.33 (2026-12-30)

- **Fixed:** AreaFix and FileFix replies reach the mailbox even when identical to an earlier one.
- **Fixed:** a new full list replaces the remembered one, so dropped areas disappear.

## 1.0.32 (2026-12-30)

- **Fixed:** the area list of BBBS hubs is now read even when the sender name includes the address (“BRoboCop 618:500/1”).

## 1.0.31 (2026-12-30)

- **New:** “Request days back” is now available for FileFix (file areas) too.

## 1.0.30 (2026-12-30)

- **New:** the overview shows the last poll per uplink and counts down to the next one.

## 1.0.29 (2026-12-30)

- **New:** screen `msg_empty` for empty areas, editable in the ANSI editor (`|XN` = area name).
- **New:** the picture list in the ANSI editor is grouped by topic.

## 1.0.28 (2026-12-30)

- **New:** `W` writes directly from the area list and the message list, and the hint line shows the key.
- **Fixed:** the note for an empty area was glued to the hint line.

## 1.0.27 (2026-12-30)

- **Fixed:** a newly requested area list is read even if it is identical to the previous one.

## 1.0.26 (2026-12-30)

- **Fixed:** the area list of BBBS hubs (robot "BRoboCop") is recognised and can be ticked.

## 1.0.25 (2026-12-30)

- **New:** echoes can now be ordered and cancelled by hand with AreaFix, as with FileFix.

## 1.0.24 (2026-12-29)

- **Fixed:** in socket doors (for example uMRC), Enter only arrived with the next key press, so the MRC scrollback closed on the first arrow key.

## 1.0.23 (2026-12-29)

- **New:** overview with a line window (one row per node) and a “Monitor” tab: connections, logins, rejected callers, received per network, top downloads, nodelists, recent sessions.

## 1.0.22 (2026-12-29)

- **New:** “Apply” after the trial run no longer reads unchanged files a second time.

## 1.0.21 (2026-12-29)

- **New:** while “Import new files” is still running, the backend shows the progress bar again after a reload.

## 1.0.20 (2026-12-29)

- **New:** the full ZIP check on mass upload can be switched off (`import_check_zip`) so large archives import faster.

## 1.0.19 (2026-12-29)

- **New:** on start the BBS ends DOSBox processes left over from its DOS doors (macOS/Linux). Other DOSBox instances are left alone.

## 1.0.18 (2026-12-29)

- **New:** coloured file descriptions from `FILE_ID.DIZ` (ANSI, PCBoard, Synchronet) and colour codes (`desc_colors`).

## 1.0.17 (2026-12-29)

- **Fixed:** after “more” in text files, lists and pictures the text stayed dark grey (introduced in 1.0.15).

## 1.0.16 (2026-12-29)

- **New:** frame animations and blinking in texts (`|AN[…]`, `|BL[…]`) and in the ANSI editor.

## 1.0.15 (2026-12-29)

- **Fixed:** the “more” line no longer stays behind in text files, lists and pictures.

## 1.0.14 (2026-12-28)

- **Changed:** the reply hint is spelled out in the message header, above the separator line.
- **New:** a coloured line between a message and the command bar, editable under Texts (`msg.rule`; a single space hides it).

## 1.0.13 (2026-12-28)

- **Fixed:** after “more” the rest of a long message stayed dark grey.

## 1.0.12 (2026-12-28)

- **Fixed:** ANSI art in network areas shows as a picture instead of garbage; messages already stored are restored when displayed.

## 1.0.11 (2026-12-28)

- **New:** push notifications to your phone via ntfy (`ntfy_url`): login, new registration, sysop page.

## 1.0.10 (2026-12-28)

- **New:** E-mail to the sysop on every new registration (`notify_email_new_user`) and statistics by e-mail, e.g. weekly (`report_days`), to `report_email`.

## 1.0.9 (2026-12-27)

- **New:** Uploads always leave a minimum of free space (`upload_min_free_mb`, default 500 MB).
- **New:** The nodelist browser searches the lists of all networks together; cleanup keeps the last four of each list.

## 1.0.8 (2026-12-27)

- **Fixed:** Long area and folder names are no longer cut after 22 characters in the list; the footer fits into 80 columns.
- **New:** The CD drive reads the file database `FILES.DAT` (Night Owl CDs) and can reload the descriptions of an inserted disc.

## 1.0.7 (2026-12-27)

- **Fixed:** “Open DOSBox for setup” now shows the window on the BBS computer’s desktop even when the backend runs over SSH, and says so when no window can open.

## 1.0.6 (2026-12-27)

- **New:** CD drive (Areas → CD drive): ISO files and copied BBS CDs become download-only file areas. See “Mounting BBS CDs”.

## 1.0.5 (2026-12-27)

- **New:** the home page can show the browser terminal inside the page (“Show the terminal inside the page”), framed in the theme’s style (`term_top`, `term_bottom`, editable in the ANSI editor).
- **Fixed:** the code explanations sit at the bottom of the text editor so the preview stays next to the field.

## 1.0.4 (2026-12-27)

- **Fixed:** under “Texts” a clicked color often did not show in the preview. It now colors the selected text or replaces the existing color code.
- **New:** the text editor under “Texts” explains all codes and placeholders.

## 1.0.3 (2026-12-27)

- **New:** taglines per language (`config/taglines.de.txt`, `taglines.en.txt`).
- **Changed:** the selection bar colour is no longer a menu item for callers. It is set in the backend only; earlier personal choices no longer apply.
- **Changed:** transfer protocol, controls, language, theme and your own details are now picked from a list instead of cycling.

## 1.0.2 (2026-12-27)

- **Changed:** real name and birth date can only be entered in the profile while empty. After that only the sysop changes them.
- **Fixed:** “switch language” disconnected the caller.

## 1.0.1 (2026-12-27)

- **Fixed:** in the message list a long subject ran into the name. The columns are now separated and the subject uses the free width.
- **Fixed:** when reading, the page pause came too early and left lines empty at the bottom.
- The “more” line disappears after the key press and no longer cuts text and pictures apart.

## 1.0.0 (2026-12-27)

**The first finished release.** Phosphor is in real use: callers via Telnet, SSH and browser, messages and files from several FidoNet-style networks, local doors and games on DoorParty, run from the control panel, with a manual in German and English.

- Compared with 0.100.0 only the tests were improved.

## 0.100.0 (2026-12-27)

- **Posting an advertisement:** your BBS’s own text goes to the chosen boards at a set interval (Einstellungen → Grundlagen → Werbetext).

## 0.99.4 (2026-12-27)

- The hub’s lists are now grouped into **Not ordered**, **Ordered** and **Set up**.

## 0.99.3 (2026-12-27)

- The hub’s list now shows next to every board and file area whether it is **ordered** or already **set up**.

## 0.99.2 (2026-12-27)

- Area lists: descriptions now run up to the frame instead of being cut after 30 characters.

## 0.99.1 (2026-12-27)

- **Fixed:** with the connection limit on, the BBS banned itself (`127.0.0.1`) because the control panel’s status check was counted.

## 0.99.0 (2026-12-27)

- **RLogin doors (DoorParty):** a new door type “Another server” hands callers over to a game server, optionally through a built-in SSH tunnel. See the example under Doors in the manual.

## 0.98.0 (2026-12-27)

- **Notes on the door menu:** System → Doors now says why a game is missing from the menu “doors” (key taken, no fixed item, more games than places on the picture) and which menu items point to a door that does not exist.

## 0.97.1 (2026-12-27)

- Download packages: each one carries its own `FILE_ID.DIZ` naming the system and how to install it.

## 0.97.0 (2026-12-27)

- Reading messages and mail now shows an ANSI header picture (`head_read`, editable in the ANSI editor). New welcome mail for new users.
- Messages and mail: long lines now wrap between words instead of in the middle of one.

## 0.96.2 (2026-12-27)

- Registration: a rejected password only repeats the password prompt; the handle is kept. The password rules are shown before a new password is entered.

## 0.96.1 (2026-12-27)

- Backend: the “Areas” page now shows message and file areas in two tabs.

## 0.96.0 (2026-12-26)

- Plugin pictures can be edited in the ANSI editor (`<plugin>-<name>.ans`); the theme copy takes precedence.

## 0.95.1 (2026-12-26)

- File lists: if the next file does not fit completely, it now shows partly instead of not at all.

## 0.95.0 (2026-12-26)

- The ANSI gallery now has a lightbar.

## 0.94.1 (2026-12-26)

- After "request list" and the next call the panel shows what the hub offers as a checklist (AreaFix and FileFix).
- The FileFix buttons (list, my areas, order, cancel) are now on the **Dateien (TIC)** page.

## 0.94.0 (2026-12-26)

- The file list and the detail view show who uploaded a file.
- Arrange: top-level folders can be sorted and given divider lines.
- Terminals with the DOS character set no longer show "??" for arrows and quotes.

## 0.93.1 (2026-12-26)

- Rescan at the uplink: one field for the number of days (1 to 365) instead of two fixed buttons.
- Net folders are described with their own network name instead of "FidoNet" everywhere.
- Backend: the "discarded mail" box now lists only echoes without a board.
- Backend: the network pages showed "null" between the boxes when no mail was held back.

## 0.93.0 (2026-12-26)

- Backend settings split into tabs of at most twelve fields, with a visible search field.

## 0.92.0 (2026-12-26)

- New files announcement: a message listing the newest files is posted to chosen boards at an adjustable interval, also over the network.
- "Get full file list" now delivers `FILES.ZIP` with one text file per file area.

## 0.91.0 (2026-12-26)

- Inbox with a lightbar: pick messages with the arrow keys, Enter reads, `D` deletes after asking.

## 0.90.5 (2026-12-26)

- Board descriptions: lists with mixed-case names (such as `BlackICEbbs`) are now read. The default line names the net instead of "FidoNet".

## 0.90.4 (2026-12-26)

- Nodelists and nodediffs arriving via TIC now reach the nodelist browser too (setting to accept new nodelists automatically).

## 0.90.3 (2026-12-26)

- Net boards you add by hand in the backend now go into the folder of their net, like the ones created automatically.

## 0.90.2 (2026-12-26)

- Echoes with special characters in their name (such as `ESP.S&F`) now get a board automatically. Held mail for them is filed on the next toss.

## 0.90.1 (2026-12-26)

- The template for new plugins and the handbook example use the key `Z`. `Y` belongs to sysop chat since 0.85.0, so new plugins failed to load. Own plugins that use `Y` need a free key.

## 0.90.0 (2026-12-26)

- Holiday screens: on the first call of a holiday the BBS shows a matching ANSI picture (New Year, Easter, Advent, Christmas, New Year's Eve and more). Own days with `holiday_days`, switch off with `holiday_screens`.
- Handbook: corrected the outdated statement that there is no country blocking.

## 0.89.0 (2026-12-22)

- Reply tracking in the message reader: above a reply it says what it answers. `O` jumps to the original, `E` to the first reply, `X` to the next reply to the same original. For network areas the link comes from the `REPLY` line.
- BBS list: dial another BBS by telnet with `D`. Settings `bbslist_dial` (default: off) and `bbslist_dial_level`; public addresses only, internal ones are blocked.

## 0.88.0 (2026-12-22)

- Header screens for the simple pages: hall of fame, who is online, last callers, user list, one-liners, polls, my profile, nodelist, private mail, statistics, system information, time bank, manual, ANSI gallery, sysop area, chat, doors and ranks. With ANSI they replace the title line; they are screens of the theme (`head_toplists`, `head_who` …) and editable in the ANSI editor. The default theme and Gehirn ship their own.

## 0.87.0 (2026-12-22)

- Sysop chat: whoever pages the sysop first sees a calling window (“Calling the sysop”, with a moving bar, the waiting time and Esc to cancel). Only when the sysop answers does it become the split screen.
- BBS list with ANSI: lightbar in a frame with a header (`head_bbslist`) and a card per entry (`bbs_detail`), both screens of the theme and editable in the ANSI editor; default and Gehirn ship their own.
- Both windows (`sysopchat_ring`, `sysopchat_split`) are screens of the theme and can be changed in the ANSI editor; default and Gehirn ship their own.
- In the control panel the chat is now a split screen too: the sysop at the top with the input line, the caller below, whose half-typed line you can read live.

## 0.86.0 (2026-12-22)

- The sysop page now reaches you in the control panel too: while it is open in the browser, callers can page the sysop even if nobody is logged in at a terminal. A banner “alice is paging the sysop” appears bottom right with a sound (every 20 seconds) and an “Answer” button; the chat then runs as a window in the panel. The caller still sees the split screen.

## 0.85.0 (2026-12-22)

- New sysop chat: whoever pages the sysop (main menu `Y` or `/page` in the chat) gets a split-screen window; the sysop types at the top, the caller at the bottom, every key arrives at once. Without ANSI there is a simple line view.
- The sysop is notified at once: a banner on the top screen line and a bell, repeated every 20 seconds (not during games and file transfers; there the notice waits for the next menu). New settings `page_bell` and `page_wait_minutes`.
- The default and gehirn themes have their own header art (`head_sysopchat`).

## 0.84.0 (2026-12-21)

- New “Backup” page in the control panel: state and warnings, schedule, second target (USB stick, network drive, cloud folder) with file mirroring, own command, download.

## 0.83.1 (2026-12-21)

- Backups (`data/backups`) are now created readable by the owner only (folder 700, files 600).

## 0.83.0 (2026-12-21)

- Network boards: when the BBS creates a board or file area without a description, it asks the hub for its list itself (%LIST to AreaFix or FileFix, at most once a week) and fills in the descriptions.

## 0.82.2 (2026-12-21)

- Board list: the question and the search word are on a line of their own instead of after the key line.
- Boards and file areas of other networks no longer say “FidoNet” in their description but carry the network name.

## 0.82.1 (2026-12-21)

- The configuration `bbs.json` (with relay and uplink passwords) is now written readable by the owner only (mode 600).

## 0.82.0 (2026-12-20)

- Log view (System → Log): search filter, 200 to 5000 lines, older (rotated) files and a pause switch.
- Log view: under “More logs” every other `*.log` and `*.out` of the instance (door, network and web logs) can be chosen.

## 0.81.0 (2026-12-20)

- Control panel (areas): collapse/expand folders, search, right-click menu and copying areas.
- Subscribing to boards directly in the board list (S, F, /, A, N); the message at login names new posts in subscribed boards and private mail separately. New network boards and new users start without subscribed network boards (setting `echo_subscribed`).

## 0.80.1 (2026-12-20)

- File lists: the name column uses the window width; long names are shortened in the middle so start and end stay readable.

## 0.80.0 (2026-12-20)

- At login the BBS asks whether to read new private mail right away.

## 0.79.2 (2026-12-20)

- “Import new files” no longer stops at 2000 files and runs in the background.

## 0.79.1 (2026-12-20)

- “Import new files”: the file list is collapsed and only shown on demand.

## 0.79.0 (2026-12-20)

- File descriptions from audio metadata (MP3, WAV, FLAC, OGG, M4A, tracker modules), as a track list for ZIP.
- “Import new files” shows a progress bar.
- Tags of new areas may have 40 instead of 16 characters.

## 0.78.2 (2026-12-20)

- The control panel language is stored in the BBS: in the app window (desktop shortcut) it jumped back to German.

## 0.78.1 (2026-12-20)

- Control panel language: two buttons instead of a drop-down (the choice did not arrive in every browser).
- Overview: the uptime is now correct when the BBS runs as a service, and keeps counting.
- Overview: “running since” shows years, months, days, hours and minutes.

## 0.78.0 (2026-12-20)

- Control panel in English: automatic language choice, switcher, question during setup.

## 0.77.0 (2026-12-20)

- Info texts at login: text or ANSI file, on/off, frequency, minimum level, date range, menu command infotexts.

## 0.76.0 (2026-12-20)

- Own network administration: application (netjoin), address and password assignment, info pack, nodelist.

## 0.75.0 (2026-12-20)

- New users can be put into groups automatically.
- Promotion through use with a configurable limit, a message to the user and a rank table (menu command ranks).
- Points system: configurable points for actions, daily maximum, promotion by points.

## 0.74.0 (2026-12-20)

- Registration: first and last name separately; questions and required fields as a table of check boxes.
- New details (ZIP code, mobile phone, about you) and settings (date format, editor, subject list).

## 0.73.2 (2026-12-20)

- Menu pictures taller than the terminal (25 lines with 24 visible) no longer scroll away at the top.
- ANSI editor: the guide line now sits after line 24, and the border of the drawing area ends exactly at the picture edge.
- Menu editor: new field for the hotkey colour; new entries take over the colours of the existing ones.
- Menu editor: a template sets the brackets and colours of the hotkey per menu.
- New user registration: the handle is typed on its own line; long custom questions wrap before the input.

## 0.73.1 (2026-12-20)
- Handbook: putting the homepage on the internet with HTTPS, with and without a NAS.

## 0.73.0 (2026-12-20)
- New: a **homepage** on the web server with themes, set up under Appearance → Homepage. The browser terminal then lives at `/terminal`.

## 0.72.1 (2026-12-20)
- Fixed: screens using the **full width** (80 columns, e.g. frames) had a blank line after every row in some terminals.
- Fixed: the **ANSI editor** preview showed vertical lines (frames) with gaps.

## 0.72.0 (2026-12-20)
- New: **scrolling text**, set in the ANSI editor or in text with `|TK[text]`.

## 0.71.4 (2026-12-19)
- Fixed: **ESC** now returns from any submenu to the previous menu, even without a “back” item.

## 0.71.3 (2026-12-19)
- Fixed: in the control panel’s retro look, **button labels** in highlighted table rows were invisible.
- Fixed: the **menu editor** now offers the actions of enabled plugins (group “Plugins”) and saves them; `menucheck` accepts them too. If you place one in a menu yourself, the automatic menu item is left out.

## 0.71.2 (2026-12-19)
- Handbook: mounting an external disk at boot.

## 0.71.1 (2026-12-19)
- New: **allow a folder** (e.g. on an external disk) directly in the folder picker.

## 0.71.0 (2026-12-19)
- New: **plugin API 1** for third-party developers: packages with `plugin.json`, tools `plugin new/check/test/pack`, an **extensions** page, new events.

## 0.70.1 (2026-12-19)
- Fixed: after a restart the **SSH port** could stay busy for up to a minute, keeping the BBS from starting.

## 0.70.0 (2026-12-19)
- New: **theme manager** and **your own languages**.

## 0.69.1 (2026-12-19)
- New: **separator line and area rows** can be restyled under “Texte”.

## 0.69.0 (2026-12-19)
- New: **separator lines** in the message and file area lists, and drag-and-drop **arranging** in the control panel.

## 0.68.2 (2026-12-19)
- `run.out` is capped at `log_max_kb` while running; the manual explains log sizes.

## 0.68.1 (2026-12-19)
- New: the folder chooser can **create a new folder**.

## 0.68.0 (2026-12-19)
- New for menus: **statistics commands** (`usage`, `daystats`, `msgstats`, `yearstats`, `sysinfo`, `levels`, `lastuploads`) and **single top lists**, plus “most downloads” and “messages per call”.

## 0.67.1 (2026-12-19)
- Manual: added the `y` condition to access expressions, corrected the Mystic comparison about real names.

## 0.67.0 (2026-12-19)
- New in menus: **wire the arrow keys per item** (grid) and the commands **`msg_board`** and **`msg_post`** for a fixed board.

## 0.66.0 (2026-12-19)
- New in menus: **access per menu with a fallback menu**, **global items** and a command chain **after each item**.

## 0.65.0 (2026-12-19)
- New in menus: **yes/no and password questions**, a **condition per command**, `break`, `text`, `pause`, `callers:count`.
- New: the menus **`login`** and **`logoff`** run by themselves.

## 0.64.0 (2026-12-19)
- New: the BBS **answers PING netmail**, marks outgoing mail with the **time zone** and tells callers that netmail is not truly private.
- New (hub): undeliverable netmail is **returned to the sender with the reason**.

## 0.63.0 (2026-12-19)
- New: **networks requiring real names**: per network you can require posting under the real name.
- New: downloads support **Ymodem-G** (no acknowledgement per block, much faster): just pick Ymodem-G in your terminal program.
- New: file lists can be **sorted by name** (setting).
- New: `files-pack` removes file entries whose file is missing (without `--yes` it only lists them).
- New: event action **post a text file to a board**.

## 0.62.0 (2026-12-19)
- Events can now run **hourly**, start several programs in a row and **make up missed runs**.
- New actions: **notice to all callers**, **warn and log off callers**, request AreaFix and FileFix lists.
- The overview warns about **failed events**; `semaphore:-name` removes a signal.
- Fixed: a failed call makes the "call the uplinks" event count as failed.

## 0.61.0 (2026-12-19)
- New: events can wait for **signals (semaphores)**, for example a new message, new mail, received packets, an upload or a new user. That way your own mail goes out at once.
- New: menu command `semaphore:name` to set your own signals.

## 0.60.0 (2026-12-19)
- New: **Events can be handled in the panel** (Tools → Ereignisse): a list with the last run and its result, "run now", enable and disable, delete and a form for new entries.
- New: the list shows the **next run as a countdown** and explains **what each event does**.
- New: **Built-in actions** for events (`action` instead of `command`): backup, maintenance, purge, mass upload and calling the uplinks.

## 0.59.0 (2026-12-19)
- New: **Descriptions for automatically created boards and file areas.** `Areadesc` from the TIC file and the lists from the hub's AreaFix and FileFix ("Request list") supply the text. It is filled in at once for new areas and replaces only the default line "FidoNet echo …" in existing ones. Descriptions you wrote yourself are left alone.

## 0.58.0 (2026-12-19)
- Fixed: **The lightbar bar was not visible in the framed lists (boards, file areas, file lists).** It got the frame's colour instead of its own bar colour and so had no background. Now the bar colour from the profile, the BBS setting or the theme applies.
- New: **Order file areas in the panel** (Network → areas, under "FileFix at …"): enter the names, "Order" or "Cancel". The request goes as netmail to the uplink's FileFix.

## 0.57.1 (2026-12-19)
- New: **Boards and file areas in a network's folder are in alphabetical order.** New boards and file areas slot in by name (case does not matter); ones that already exist are sorted once at the first start. If you rearranged them by hand, your order is left alone.

## 0.57.0 (2026-12-19)
- New: **ESC in the editor opens an ANSI window** with the commands (save, park as draft, abort, spell check, delete/cut/paste line, reflow paragraph) instead of the command line. The `edit_menu` picture and the `edit` menu can be changed in the panel; new action `editcmd:<command>`. Without a picture the command line stays.
- New: **The header above the text is a picture** (`edit_head`, up to eight lines): `|SU` = subject, `|WH` = board or recipient. It applies to messages, private mail, netmail and broadcasts.
- New: **Display name per network** (`title`, panel: Network → network → Display name): this is what the folder in the message and file tree is called, with capitals. When it changes, the folder moves along with all its boards.
- "gehirn" theme: header and command window in the theme's style.

## 0.56.0 (2026-12-19)
- New: **A board opens with the subject list.** With the lightbar a board first shows all messages with number, subject, sender and date, the bar on the first unread one. Enter opens the message, Q leads back to the list. Without the lightbar everything stays as before
- New: **Replies quote the original in the text, as in email.** "On …, Name wrote:", below it the original with `> ` in front (without signature, tearline, origin line and tagline, at most 40 lines) and a blank line to continue on. Applies to messages and private mail, in the full-screen and the line editor. The quote window (Ctrl-Q) only exists when there is nothing to quote
- New: **When another network is renamed, its data and the folder in the message tree follow.** The network is recognised by its uplinks. Before, subscriptions, automatically created boards and the nodelist stayed under the old name and the folder kept the old name

## 0.55.3 (2026-12-18)
- Fixed: **held mail did not get a board although automatic creation was on.** When re-checking waiting mail no boards were ever created, only for newly arriving mail. Mail that had arrived before the option was switched on (29 packets in Fidonet) therefore stayed for good. Now the re-check creates boards too (with patterns and daily limit), and switching the option on or changing the patterns triggers it

## 0.55.2 (2026-12-18)
- SSH: besides Ed25519 the BBS now also offers RSA and ECDSA host keys and CBC ciphers so that older terminal programs (SyncTERM) can connect over SSH

## 0.55.1 (2026-12-18)
- New: **Insert all games as items** in the menu editor. Every door becomes a menu item of its own that can be renamed, given another key, moved or deleted; the games list is no longer a single automatic list

## 0.55.0 (2026-12-18)
- Changed: the **games list is a menu** ("doors" in the menu workshop). Before it had an ANSI picture with fixed places you could not set and no menu. Now you set the ANSI file, columns, first row, rows per column and width there; the caller's doors appear as menu items `door:key`, plus fixed items such as "Back". Single games can be put at a place of their own with `x`/`y`/`width` in `doors.json`. New in the menu editor: "Insert the caller's games"; the arrange window shows the game places as dashed boxes
- The Enter key in the games list now starts the marked game (the games are on top, "Back" with key Q below)

## 0.54.1 (2026-12-18)
- New: **FILE_ID.DIZ** for all download packages. Every `.zip` holds it at the top, and there are `…-linux.zip` and `…-debian.zip` (the `.deb` with FILE_ID.DIZ); this lets the packages be uploaded into a board's file areas and describe themselves. The file is also in the project's main folder and is rewritten with the version at build time (45 characters wide, 14 lines, frame and blocks in CP437, no control codes)

## 0.54.0 (2026-12-18)
- New: **arrange items on the picture** in the menu workshop. Shows the menu's ANSI file; items are placed with a click and moved with the mouse (column and row go into x and y). A new item such as "MRC chat" with `door:C` can be put on the picture without counting cells

## 0.53.1 (2026-12-18)
- New: handbook page "MRC chat with uMRC"; `door:KEY` also starts **hidden** doors (level and groups still apply), so a door such as the MRC chat sits in the main menu instead of the games list

## 0.53.0 (2026-12-18)
- New: **socket handle for doors** (`"socket": true`, macOS/Linux only). As with Mystic the program gets a handle whose number is in DOOR32.SYS and as `{socket}`; in the door editor as "Socket-Handle statt Pipes". Door32 programs such as uMRC (Multi-Relay Chat) run this way
- Fixed (tests): two tests adjusted to the intended behaviour of 0.49 to 0.51.1 (files that are not mail go to `other/`; filed files count from the day they were filed)

## 0.52.0 (2026-12-18)
- New: **tabs in the overview.** Statistik (14 days, logins by hour, busiest users, largest boards), Live-Netz (connections, folders and uplinks per network with "Jetzt abrufen") and Ereignisse (operating log and administration, filterable)
- New: **menu workshop with an action picker.** "Aktion wählen …" lists every function of the BBS with a description; `goto`/`gosub` ask for the target menu
- New: **Mystic codes** as actions (GO, GS, GR, FA, MN, MC …) and the action **`door:KEY`**, which starts a door directly
- Changed: the sidebar group "FidoNet" is now **Netzwerk** (networks and uplinks, boards, files); the uplink card is tidied (passwords, netmail, hub, files in collapsible groups)
- Fixed: the **user count** in the overview counted deleted (anonymised) accounts

## 0.51.1 (2026-12-18)
- Fixed: **filed files from the hub were deleted too early.** Files in `other` (for example `.tic` and ZIPs while TIC is off) were deleted after 30 days, counted from the timestamp the hub gives the file, not from the day it arrived. Old files from a hub were gone at once. Now the day the BBS filed them counts

## 0.51.0 (2026-12-18)
- New: **create file areas for new TIC areas automatically** (switch per network, like for boards). If your uplink sends a file for an unknown TIC area, the BBS creates the file area and subscribes it at the uplink. Only with the right TIC password, only for uplinks you call yourself, and only for areas matching the patterns
- New: **folder per network.** Automatically created boards and file areas go into a folder named after the network (for example "Fidonet") and appear grouped below it in the message and file menus. Can be switched off
- Changed: boards and file areas share the daily limit for new areas

## 0.50.0 (2026-12-18)
- Fixed: **replies to netmail now go back out as netmail.** Before, "Reply" in the mailbox only said "user not found", because the sender ("Name (2:240/1)") is not a local user. Now the BBS fills in name and address itself, the subject becomes "Re: …", and the reply lands in the netmail outbox
- New: **netmail is marked with `@` before the sender in the mailbox list**, ordinary mail is not

## 0.49.0 (2026-12-18)
- New: **"Look back 2 days" and "Look back 7 days"** at the uplink (AreaFix `%RESCAN D=n`, as in Mystic). The hub sends the messages of the last days for all subscribed echoes again. Together with "Create boards automatically" this creates the boards for all active echoes at once, with content

## 0.48.0 (2026-12-18)
- New: **create boards for new echoes automatically** (as in Mystic). Switchable per network under "More settings". If one of your uplinks sends mail for an echo without a board, the BBS creates the board (short code taken from the echo name, at most 20 characters, unique) and subscribes it at the uplink. The mail arrives at once, also from large bundles
- Safeguards: only echoes matching the configured patterns (default `*`, for example `*.GER FSX_*`), at most 500 new boards per day (adjustable up to 5000), and only for peers you call yourself, never for downlinks
- Automatically created boards are listed in `data/ftn/auto_areas.json` (extra networks under `nets/<name>/`), not in `ftn.json`, and survive a restart

## 0.47.0 (2026-12-18)
- Fixed: **One broken packet no longer spoils the whole bundle.** Previously a bundle with thousands of good packets was set aside as unusable as soon as a single packet had an error (such as "unterminated string"). Now only that packet is skipped (and counted) and the rest is processed; up to three broken packets per bundle are kept in the `bad` folder for inspection
- Fixed: fields longer than the packet format allows (name, subject) no longer cause an error, they are shortened
- Fixed: an oversized or over-packed entry in a bundle skips only that entry
- New: AreaFix commands `%LINKED` and `%UNLINKED` (as in Mystic) for requests to your BBS; the panel has "My boards" and "Not yet subscribed" buttons at the uplink
- New: **FileFix requests** to the uplink from the panel (list, my areas), using the same password as AreaFix

## 0.46.1 (2026-12-18)
- Faster: when receiving many small BinkP frames (for example 512 bytes from a Mystic hub) there is no longer a timeout object per frame. Receiving takes about a twentieth of the CPU time, which relieves the Raspberry Pi in particular with large bundles

## 0.46.0 (2026-12-18)
- New: **large bundles (backlog at the hub) are fetched and processed packet by packet** without stopping the BBS. Limits: 1 GB per file (before: 32 MB), 2 GB per call, 512 MB free space
- New: per-network setting **"Post für Echos ohne Brett"**: automatic (keep, discard from large bundles), always keep, always discard. What was discarded is shown on the Echomail page and in the poll log
- Changed: up to 50,000 messages per packet (before: 2,000); too many messages is no longer an error; zip-bomb protection by packing ratio instead of total size
- Changed: when the store for held mail is full, the rest counts as discarded instead of an error, with one warning per pass

## 0.45.1 (2026-12-18)
- Fixed: a call to a hub with a large backlog aborted with "unexpected data frame" when it offered a file over 32 MB. Such files are now skipped cleanly and the call carries on
- New: several networks on the same hub call one after the other instead of at the same time
- New: when a call aborts, the poll log shows `Last frames: …` (the last frames, without passwords); empty data frames are no longer an error

## 0.45.0 (2026-12-18)
- New: **mail for echoes without a board is held** instead of discarded (`data/ftn/held`). The Echomail page shows which echoes have how many messages waiting; after creating the board and a restart they are sorted in (without duplicates). Limits: 30 days, 5000 packets, 256 MB
- New: `.tic` files, nodelists and other files that are not mail are filed in `data/ftn/other` instead of "unusable" in `bad`; refused `.req` files stay in `bad`
- Changed: toss counters gained `held` and `other`

## 0.44.0 (2026-12-18)
- New: **Mystic-style poll log** (`data/logs/fidopoll.log`): connection, the remote's details, files, session end, reasons for failures, also for calls *to* you. In the panel the "Protokoll" button at the uplink and under System → Protokoll
- New: "Jetzt abrufen" reports when the running BBS still has an older setting (host, port, TLS, password) instead of calling with it
- Changed: Phosphor reports its real version number to the remote

## 0.43.0 (2026-12-18)
- New: **"Jetzt abrufen"** button per uplink (FidoNet → Server and Echomail). The call runs in the running BBS; the panel shows "running …" and then time and result. The result of every call, automatic ones too, is kept in `data/ftn/last_poll.json`

## 0.42.0 (2026-12-18)
- New: **domain per network** (`domain` in `ftn.json`, field "Domain" under FidoNet → Server). With a domain the BBS reports itself in BinkP as `21:1/100@fsxnet`. Empty: as before

## 0.41.0 (2026-12-18)
- New: **log settings** (`log_level`, `log_max_kb`, `log_keep`), **BinkP times** (`binkp_timeout`, `binkp_session_minutes`), **BBS location** (`bbs_location`, variable `|BL`)
- New: the overview shows for each port whether it answers on this computer

## 0.40.0 (2026-12-18)
- New: origin line **per echo** (`areas` → `origin` in `ftn.json`), otherwise the network's, otherwise the BBS name
- New: handbook page "Phosphor and Mystic: where is what"

## 0.39.0 (2026-12-18)
- New: **limits per security level**. The "Levels" page sets minutes, download MB, messages, **calls per day**, ratio factor, start credit, time bank and start menu per level (`config/levels.json`, applies immediately). Precedence: user over level over general setting; without the file nothing changes

## 0.38.0 (2026-12-18)
- New: **protection against attacks**. Ban an address after too many connections in a short time (even without a login attempt), time to log in, **country blocking** via address lists (`phosphor countries ru cn`), a custom text for blocked callers (`config/blocked.txt`) and a program on every IP ban, for example for the firewall. Everything is off by default; handbook "Security"

## 0.37.0 (2026-12-18)
- New: the control panel overview shows whether **Zmodem (lrzsz), unpackers (7-Zip), DOSBox-X, asyncssh, openssl and pywebview** are present. Missing ones come with the **install command for your system** (Linux/Raspberry Pi, macOS, Windows) and a copy button; red if your settings need it

## 0.36.2 (2026-12-18)
- Fixed: the word "null" appeared at the top of the control panel overview when there is no new version (the empty notice was inserted as text). Empty building blocks are now skipped everywhere
- Fixed: the app window of the control panel (for example on the Raspberry Pi) stayed empty when browser storage is not allowed there: menu and content did not appear. Without storage the manual language now defaults to German instead of aborting the script

## 0.36.1 (2026-12-18)
- New: the control panel points out a **newer version** (overview and the version label at the bottom left). It asks GitHub anonymously at most every 12 hours and downloads nothing; can be turned off in Settings → "Point out new versions"

## 0.36.0 (2026-12-18)
- New: **colour of the selection bar** is adjustable: per caller in the profile (key `C`), per menu and per item in the menu workshop, for the whole BBS in Settings and per theme (`bar.color`). Names or codes like `|20|15`
- New: **door management** in the control panel: reorder games with arrows, hide them (`"hidden"`) and spot duplicate keys at once
- New: menu workshop: **copy a menu as a new menu**; bar colour per menu; the menu check knows `bar`

## 0.35.4 (2026-12-18)
- Fixed: in the games menu with an ANSI picture (for example the "gehirn" theme) the prompt in the last row pushed the whole picture up by one row in 24-row windows. Moving the bar then showed entries twice and two bars at once. The prompt is now placed in the last row without a line break; if the picture leaves no free row, the BBS shows the plain list

## 0.35.3 (2026-12-18)
- Fixed: on Python 3.12/3.13 (Raspberry Pi OS Trixie) the caller was disconnected after a door ended ("read() called while another coroutine is already waiting"). Cancelled reads now release the connection completely

## 0.35.2 (2026-12-18)
- The control panel recognises a BBS running as a systemd service (no more false port-conflict error) and controls it with `sudo -n systemctl`; the setup assistant adds a narrowly scoped sudo rule for it on request

## 0.35.1 (2026-12-18)
- Setup assistant: where pip is locked (Debian, Raspberry Pi OS, Ubuntu) extras are installed with `apt`; without a display pywebview is not offered

## 0.35.0 (2026-12-18)
- Setup assistant `phosphor setup` and double-click files for Windows, macOS, Linux; “Phosphor BBS” shortcut (desktop, Start menu, application menu), start at boot as a service
- `phosphor remote`: open the control panel of a BBS on the Raspberry Pi on your own computer through an SSH tunnel

## 0.34.0 (2026-12-18)
- Two multiplayer doors are bundled and added by `init`: Radio Silence (F) and Spurlos (S)

## 0.33.0 (2026-12-18)
- Lightbar in all choice menus: doors, command lines (messages, mail, files, sysop), theme choice, login menu

## 0.32.1 (2026-12-17)
- Manual page "Putting the BBS online"

## 0.32.0 (2026-12-17)
- Backups with DOS doors move to other machines: game folders relative to the instance; old absolute paths are found again under `doors/`

## 0.31.0 (2026-12-17)
- Warning about a missing unpacker (log and overview), `Entpacker installieren.bat` for Windows

## 0.30.0 (2026-12-17)
- ARJ, LHA, 7z, RAR: an available unpacker is chosen automatically (7-Zip, bsdtar), `archivers` command, 7-Zip in the install script, `descriptions` fills in missing ones

## 0.29.0 (2026-12-17)
- DNS blocklists, anonymous FTP, STARTTLS for POP3 and NNTP, QWKE, BinkP resume, mouse in menus, spell check

## 0.28.0 (2026-12-17)
- Exempt single users from the idle limit (user editor `N`)

## 0.27.0 (2026-12-17)
- Write the top lists to a screen file (`toplists`)

## 0.26.0 (2026-12-17)
- Reset the password by e-mail (`password_reset`, off by default)

## 0.25.0 (2026-12-17)
- Import echo lists (`import-echos`, FIDONET.NA and FILEBONE.NA)

## 0.24.0 (2026-12-17)
- Outbound telnet as a menu action (`telnet:host:port`)

## 0.23.0 (2026-12-17)
- Download queue: “download and hang up” (`H`)

## 0.22.0 (2026-12-17)
- Read text files inside ZIP archives

## 0.21.0 (2026-12-17)
- Up to five drafts; keep as draft on purpose (ESC `M`, `/e`)

## 0.20.0 (2026-12-17)
- AreaFix: `%ALL`, `%-ALL` and `%RESCAN`

## 0.19.0 (2026-12-17)
- Themes can bring their own ANSI picture for the games menu

## 0.18.0 (2026-12-17)
- ANSI gallery with SAUCE details (main menu `A`)

## 0.17.0 (2026-12-17)
- Set read pointers: all read, or new again from a date (message menu `Z`)
- Forward messages (`F`) and reply privately (`M`)
- Editor: reflow paragraphs, cut and paste lines, jump and delete by word

## 0.16.0 (2026-12-17)
- Own registration questions (`reg_question1` to `3`)
- Doors also get `CHAIN.TXT`

## 0.15.1 (2026-12-17)
- Manual: own page "Optional packages: SSH and ZModem"

## 0.15.0 (2026-12-17)
- New: `Zusatzpakete installieren.command` sets up asyncssh and lrzsz
- ZModem is also found when Homebrew's folders are not in the search path

## 0.14.0 (2026-12-17)
- Netmail flags Crash, Hold and Direct for the sysop
- Fixed: an interrupted netmail text could be offered for a public board
- Manual: outdated "not included" notes corrected, FidoNet intro and glossary extended

## 0.13.0 (2026-12-17)
- Echo groups: AreaFix permission and ordering of whole groups (`@NAME`)

## 0.12.1 (2026-12-17)
- Internal: the scheduler can be created without an instance folder again (test `test_scheduler_due`)

## 0.12.0 (2026-12-17)
- Auto-hatch: new files of a TIC area go to the links by themselves

## 0.11.0 (2026-12-17)
- BinkP over TLS (own port, checked by authority or fingerprint)

## 0.10.0 (2026-12-17)
- Events: your own programs at set times (`config/events.json`)

## 0.9.2 (2026-12-17)
- Fixed: the example plugin `hello` was unreachable since 0.2.0 because the manual uses the same key; it is now on `I`

## 0.9.1 (2026-12-17)
- Drafts from private mail are no longer offered for public boards

## 0.9.0 (2026-12-17)
- Menu timers: a menu runs commands by itself after an idle period

## 0.8.0 (2026-12-17)
- Drafts: the text of an interrupted message is kept

## 0.7.0 (2026-12-17)
- Taglines: a random line under your messages (profile `Z`), list editable in the panel

## 0.6.0 (2026-12-17)
- Node messages: a short message to users who are online (main menu `N`)

## 0.5.1 (2026-12-17)
- Manual: search and language buttons stay put while scrolling, clean search snippets, narrow windows

## 0.5.0 (2026-12-17)
- Every topic has its own page, grouped into sections
- New walkthroughs: message areas, file collection, menu workshop, DOS games, FidoNet start

## 0.4.0 (2026-12-17)
- English chapters brought up to the German ones
- New: how-tos with examples and a field reference for `ftn.json`

## 0.3.0 (2026-12-17)
- The manual is available in German and English and can be switched (panel, BBS, command line, HTML export)
- New menu command reference: every command with argument and description
- Settings, menu and command line references in both languages

## 0.2.0 (2026-12-17)
**New for callers**
- Manual inside the BBS (main menu `H`)
- Newscan selection and quick scan
- Automatic terminal detection, theme switching
- Ignore senders
- Top lists and the complete file list `FILES.TXT`

**New for the sysop**
- Manual in the control panel and via `python3 -m phosphor wiki`
- Mail to everyone, required polls, hours for paging the sysop
- Doors including save games are in the backup

**When updating**
- Restart the BBS; the database is converted automatically. Back up first.
- Your own `menus.json` does not get new items by itself.

## 0.1.0
First release: Telnet/TLS/SSH/web, messages, files, chat, doors, FidoNet, QWK, gateways, control panel.
