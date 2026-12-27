# Phosphor BBS

A **bulletin board system for telnet, SSH and the browser**, written in pure Python and inspired by Mystic BBS. Message areas, files, doors, FidoNet, a control panel and a built-in manual, in German and English. No required dependencies, Python 3.9 or newer, runs on a Raspberry Pi too.

**[Deutsche Fassung](README.md)** · Packages under [Releases](../../releases)

![Main menu](docs/screenshots/02-hauptmenue.png)

| Control panel | Settings |
|---|---|
| ![Control panel](docs/screenshots/09-oberflaeche.png) | ![Settings](docs/screenshots/11-einstellungen.png) |
| **Message** | **Files** |
| ![Message](docs/screenshots/04-nachricht.png) | ![Files](docs/screenshots/06-dateien.png) |

## Features

| Area | What it does |
|---|---|
| Access | Telnet, telnet over TLS, SSH (with `asyncssh`), terminal in the browser; UTF-8, CP437 or ASCII |
| Homepage | Your own start page on the built-in web server with news, new files and numbers, web designs per theme, set up in the control panel; plus a sysop dashboard |
| Callers | Lightbar menus and hotkeys, registration with your own questions, profile, time bank, polls, oneliners, holiday screens, new-file announcements, BBS list (with dialling), reply tracking while reading, top lists |
| Messages | Areas, private mail, full-screen editor with quoting, drafts and spell check, search, offline mail (QWK/QWKE) |
| Files | Xmodem, Ymodem, Zmodem, queue, `FILE_ID.DIZ`, mass upload, archive viewing and extraction, ANSI gallery, folders on external disks |
| Chat | Rooms, private chat, split-screen sysop chat with page banner, watching and taking over by the sysop |
| Doors | Drop files, your own programs, DOS games via DOSBox-X, game servers via RLogin (e.g. DoorParty); included: the multiplayer games **Funkstille** and **Spurlos** |
| Networks | FidoNet (echomail, netmail, BinkP, hub, AreaFix, FileFix, TIC, nodelist), several networks side by side, QWK networking |
| Services | NNTP, POP3, incoming SMTP, FTP (also anonymous), outgoing telnet, scheduled events |
| Administration | Browser control panel, sysop menu, groups and access expressions, ratios, backup, logs |
| Design | Theme manager, your own languages, ANSI editor with scrolling text, menu workshop |
| Extensions | [Plugin interface](PLUGINS.md), configured in the control panel |

## Recently added

- **Version 1.0**
- **Advertisement** posted to chosen boards
- **RLogin doors** with an SSH tunnel, for example for DoorParty
- **Hub lists** show what is ordered and set up
- **Control panel in German and English**
- **Subscribing to boards** right in the board list
- **Backups** with a second target (USB, network drive, cloud folder) in the control panel
- **File descriptions from audio metadata**, also for ZIP
- **Info texts** at login, as text or ANSI, managed in the control panel
- **Your own network:** applications, address assignment, info pack and nodelist
- **Points** for actions and **promotion through use** with a rank table, start groups for new users
- **Registration** with first and last name and tickable questions
- **Homepage** with themes, and a guide to HTTPS with and without a NAS
- **Scrolling text**, placed in the ANSI editor or written as `|TK[text]`
- **Plugin API**: write extensions in Python, install them as ZIP files
- **Theme manager** and **custom languages**
- **ESC** returns from every submenu; plugin actions in the menu editor
- External disks: allow a folder right from the folder picker

## Installation

You need **Python 3.9 or newer**. Download the matching package from [Releases](../../releases):

| System | Package |
|---|---|
| Raspberry Pi OS, Debian, Ubuntu | `phosphor-bbs_VERSION_all.deb` |
| Other Linux systems | `phosphor-bbs-VERSION-linux.tar.gz` (also `…-linux.zip`) |
| macOS | `phosphor-bbs-VERSION-macos.zip` |
| Windows | `phosphor-bbs-VERSION-windows.zip` |

Raspberry Pi, Debian, Ubuntu:

```bash
sudo apt install ./phosphor-bbs_*_all.deb
```

```bash
phosphor setup
```

macOS, Linux archive and Windows: unpack and double-click **`Phosphor installieren`** (`.bat` on Windows, `.command` on macOS, `phosphor-installieren.sh` on Linux), or run `python3 -m phosphor setup` (`py` instead of `python3` on Windows).

Docker:

```bash
docker build -t phosphor-bbs .
```

## First steps

1. `setup` (or `init`) asks for the sysop password and creates the instance.
2. `run` starts the BBS on port 2323.
3. Connect with `telnet localhost 2323` or a terminal program such as SyncTERM.

Manual: `H` in the BBS, Help in the control panel, or `python3 -m phosphor wiki`. To be reachable from the internet, see [Going online](phosphor/docs/en/98-online.md) and [Web terminal and homepage](phosphor/docs/en/89-web.md).

## Security

Classic telnet is **not encrypted**, passwords travel in plain text. For the internet switch on SSH or TLS and read the security page of the manual.

## Status and limits

A hobby project, in real use since version 1.0. Developed and tested mainly on macOS and a Raspberry Pi. **Windows and other Linux systems have seen little testing**, as has interoperation with other FidoNet software. Bug reports are welcome.

## Documentation

- Built-in manual: [English](phosphor/docs/en), [Deutsch](phosphor/docs/de)
- [Changes per version](phosphor/docs/en/CHANGELOG.md)
- [Plugins](PLUGINS.md)

## License

[MIT](LICENSE). Use, change and share it, without warranty.
