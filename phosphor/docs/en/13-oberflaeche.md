# The control panel

Everything important without the command line: start and stop the BBS, edit settings, read logs, back up. The panel itself is in German; the manual inside it can be switched to English.

## Starting it

```bash
python3 -m phosphor app          # own window; instance folder with --dir
python3 -m phosphor gui          # server only, opens the browser; fixed port with --port
```

- **macOS:** `python3 -m phosphor app` (or a double-click on `Phosphor starten.command`) builds `Phosphor.app` in the project folder on first use, with the Swift compiler that belongs to Xcode or the Command Line Tools. Nothing is downloaded. Afterwards it opens like any app (Dock icon, window remembers size and position, ⌘O picks another instance, ⌘+ ⌘- ⌘0 zoom, ⌘R reloads). Closing the window ends only the panel; the BBS keeps running. Rebuild with `tools/build_mac_app.sh`.
- **Windows and Linux:** `Phosphor starten.bat` or `phosphor-gui.sh` open their own window when the Python package `pywebview` is installed (`pip install pywebview`, on Linux plus GTK or Qt). Without it the browser opens. This path is written but **not tested**.
- The panel's port is fixed per instance (derived from the path) so its design setting survives. If it is taken, a free one is used.

On first start the panel asks for BBS name, sysop and password and sets up the instance.

## Using it
The sidebar is grouped. **Search** (⌘K or Ctrl K, or `/`) jumps to tabs, single settings (the field is highlighted) and actions such as restarting or backing up. "Design" switches between automatic, light and dark and is remembered. Dialogs work by keyboard (Esc closes, Tab stays inside); confirmations default to cancel. In narrow windows the sidebar becomes a top bar.

## The tabs
- **Übersicht (overview):** start, stop, restart, **local call**, counters (online, users, messages, files, calls today), **who is online** with node, name, access, address, duration, area and a disconnect button, **warnings** with an open button, last callers and active ports. The BBS itself supplies the online list (`data/online.json`); disconnecting goes through a request in `data/control/`, carried out within 2 seconds and only if the same caller still sits on that node. Warnings cover: missing mail relay with e-mail confirmation on, missing or expiring TLS certificate, unencrypted Telnet on the network, SSH without `asyncssh`, web terminal reachable from outside, no or old backup (over 7 days), pending uploads and BBS list suggestions, low disk space. A BBS running outside the panel is shown as online with a note. **Tabs** (since 0.52.0): **Übersicht**, **Statistik** (calls, messages and new users of the last 14 days, logins by hour of day, busiest users and largest boards), **Live-Netz** (who is connected right now; per network the folders with inbound, outbound, held, filed and bad, per uplink the last call with "Jetzt abrufen") and **Ereignisse** (the latest from the operating log and administration, filterable by Anrufer, Netz, Verwaltung, Fehler). The sidebar group is now called **Netzwerk** (formerly "FidoNet") because it applies to every network. The user count only counts real accounts, not the network account and not deleted ones.
- **Benutzer (users):** searchable list; level, language, data, lock, limits (minutes, download MB, ratio factor, exemption), groups, password, credit, delete (anonymised, posts remain), create. The last active sysop cannot be locked, demoted or deleted.
- **Stufen (levels):** limits and rights per security level in one table (see "Daily limits").
- **Gruppen (groups):** create, change, delete; ratio factor, exemption, extra minutes and MB; members by checkbox.
- **Bereiche (areas):** message and file areas as a **folder tree**: folders and subfolders, sort with ▲ ▼, move areas and folders, levels, access expressions (checked, with error position), free downloads, restriction to groups. Only empty areas and folders can be deleted; an area tag cannot be changed later.
- **Menüs (menus):** menu editor: create own menus, change or reset built-in ones, upload ANSI files or create them as text.
- **Texte (texts):** editor for every text of the BBS with German and English side by side, search, filter and "changed only". The editor has a **colour picker** (|00–|15 foreground, |16–|23 background; a click colours the selected text, without a selection it replaces the colour code at the cursor, at the end of the text the last one; all codes are explained at the bottom of the window), placeholder buttons and an **80-column preview** with sample values. Only changes are stored in `instance/themes/<theme>/lang/<language>.json`. Before saving: no control characters, at most 2000 characters, only placeholders the text already has, balanced braces. Unknown colour codes only warn. **The running BBS reloads texts, menus and pictures within seconds, also for logged-in callers.** A broken file keeps the old state active (audit log entry).
- **Umfragen (polls):** new polls with 2 to 10 answers and a minimum level; results as bars (totals only), close, reopen, delete. At most 50 open polls.
- **BBS-Liste:** pending and approved entries; check, edit and approve suggestions, add your own. Addresses are validated, at most 2000 entries.
- **Einstellungen (settings):** all fields of `bbs.json` in groups with help and validation (ranges, times, duplicate ports, languages). Errors appear at the field; saving happens only when everything is right. "Save and restart" applies at once.
- **FidoNet and Doors:** (since 0.43.0 with a "Jetzt abrufen" button per uplink and the result of the last call) input forms. Before saving, the real loader of the BBS checks them; the old file stays as `.bak`.
- **Protokoll (logs):** `bbs.log`, `audit.log`, start output and FidoNet calls, refreshing themselves. Under “More logs” every other `*.log` and `*.out` file of the instance (door, network and web logs) is listed with its size. Plus search filter, 200 to 5000 lines, older (rotated) files and pause.
- **Werkzeuge (tools):** back up now, create a TLS certificate, reset a password (BBS stopped).
- **Handbuch (manual):** this text.

The BBS runs as its own process and stays on when you quit the panel (Ctrl-C in the terminal); the next start finds it again (`data/gui.pid`).

## Security
The panel listens only on `127.0.0.1`, its address carries a random token that changes on every start, and Host and Origin are checked against foreign web pages. It is meant for the computer the BBS runs on. From another computer use an SSH tunnel (`ssh -L 8765:127.0.0.1:8765 …` with `--port 8765`), never expose it on a network. It writes directly to the database, even while the BBS runs, and records every change with `[GUI]` in `audit.log`.

**Locking and deleting disconnect logged-in callers automatically:** every 2 seconds the BBS compares their accounts with the database, shows a note and hangs up (no note during a file transfer). A changed level applies immediately (a demoted sysop loses the sysop menu). Other changes (groups, limits, language) are partly noticed only at the next call.

Not included: restore from backup (stop the BBS, then `python3 -m phosphor restore`), approving or deleting files and moderating messages (sysop menu of the BBS) and `plugins` settings (file only).

## Programs and extra packages

On the overview, the card "Programs and extra packages" shows what is available on this computer: **Zmodem** (`lrzsz`), **unpackers** (7-Zip for 7z, ARJ, LHA, RAR, CAB), **DOSBox-X** for DOS doors, **asyncssh** for SSH, **openssl** for TLS certificates and **pywebview** for the app window (not on the Mac). Each row is green (✓ installed), grey (– not installed, optional) or red (✗ missing although your settings need it, for example an SSH port without `asyncssh` or a DOS door without DOSBox-X).

If something is missing, the **install command for your system** appears below it with a "Copy" button; "On other systems" lists the commands for Linux, macOS and Windows. Paste it into a terminal. The BBS never installs anything itself. Example for the Raspberry Pi:

```bash
sudo apt install lrzsz 7zip dosbox-x python3-asyncssh
```

Then restart the BBS (`sudo systemctl restart phosphor-bbs`). On older systems the 7-Zip package is called `p7zip-full`.

## The “Backup” page

Under **System → Backup** everything is in one place: when the last backup ran, warnings, the schedule and the existing backups with a **download** button. Some app windows do not start downloads; open the panel in a browser then.

**Second target** (recommended, as `data/backups` is on the same drive): a folder on a USB stick, external disk, mounted network drive (NFS, SMB) or a folder a cloud program syncs. On saving the BBS puts the file `.phosphor-backup` there. If it is missing later (stick removed, drive not mounted) nothing is written and the page says so. The target receives the archives (same number as locally) and, if switched on, the file areas under `files/` and `files-extern/`: only new and changed files, nothing is ever deleted there.

**Command after the backup:** runs without a shell, `{file}` is replaced by the archive, for example `rclone copy {file} cloud:bbs` or `scp {file} user@server:backup/`. It gets no input, so password prompts do not work.

Archives are **not encrypted** and contain passwords and user data. To restore: stop the BBS, `python3 -m phosphor restore FILE`; copy mirrored file areas back to `data/files`.

**Settings:** pick the group at the top, then for long groups the tab below it, for example "Users & sign-up" and then "Passwords". No page has more than twelve fields. The search field above finds any setting by name or description and jumps to the right tab. **Save** applies the changes of all tabs.

## Lines and Monitor

The overview shows one row per node: who is on it, or that it is waiting for a caller. A sysop page is marked orange.

The “Monitor” tab shows, for 7, 30 or 90 days, connections, logins, distinct addresses, rejected calls and calls ended without login, average duration, files received per network, most downloaded files (all time), nodelists and recent sessions. Counting starts with version 1.0.23. No IP addresses are stored for this, only an identifier computed with a key of this instance (`data/monitor.salt`). Entries older than 90 days are deleted when the BBS starts.
