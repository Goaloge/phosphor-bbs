# Changes by version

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
