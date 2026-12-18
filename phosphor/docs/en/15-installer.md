# Installing and starting the control panel

Every system has a **setup assistant** and a **“Phosphor BBS” shortcut** that opens the control panel with a double
click or one command. The assistant asks before every step; you type a password yourself in the terminal.

## Setup assistant

In the unpacked package (Windows, macOS, Linux archive):

| System | Double-click or run |
|---|---|
| Windows | `Phosphor installieren.bat` |
| macOS | `Phosphor installieren.command` |
| Linux, Raspberry Pi (archive) | `./phosphor-installieren.sh` |
| Raspberry Pi, Debian, Ubuntu (.deb) | `phosphor setup` |

It does these steps in order:

1. **Create the BBS:** choose a folder (suggestion `~/bbs`), sysop account and password. An existing BBS is left
   alone. The bundled games are added.
2. **Extras:** `pywebview` (own window on Windows and Linux) and `asyncssh` (SSH for callers), each on request. Where
   `pip` is locked (Debian, Raspberry Pi OS, Ubuntu) it uses `apt`; on a Pi without a display it does not offer `pywebview`.
3. **“Phosphor BBS” shortcut:** desktop and Start menu (Windows), desktop file `Phosphor BBS.command` (macOS), entry in
   the application menu and on the desktop (Linux, Raspberry Pi OS).
4. **Start at boot (Linux only):** on request as the systemd service `phosphor-bbs`. `sudo` asks for the password
   itself. Stop with `sudo systemctl stop phosphor-bbs`.
   It then asks whether the control panel may **start, stop and restart** the service. That creates
   `/etc/sudoers.d/phosphor-bbs`, checked with `visudo -cf` before it is put in place. It allows exactly the three
   commands `systemctl start|stop|restart phosphor-bbs` without a password, nothing else. Without this rule the panel
   still recognises the service but cannot control it and names the terminal command instead.

You can run the assistant again at any time. `--dir FOLDER` skips the folder question.

## Opening the control panel

With the “Phosphor BBS” shortcut, or in a terminal:

```
python3 -m phosphor app --dir ~/bbs
```

macOS shows the app `Phosphor.app`, Windows and Linux a window of their own (with `pywebview`), otherwise the browser.
With the .deb package the Raspberry Pi OS desktop has a “Phosphor BBS” entry in the application menu; the first launch
starts the setup.

## BBS on another computer (headless Raspberry Pi)

If the BBS runs on a Pi that you only reach over the network, open its control panel **on your own computer**:

| System | Double-click or run |
|---|---|
| Windows | `Phosphor Pi verbinden.bat` |
| macOS | `Phosphor Pi verbinden.command` |
| Linux | `./phosphor-pi-verbinden.sh` |
| everywhere | `python3 -m phosphor remote user@address` |

It asks for `user@address` (for example `pi@192.168.1.50`) and remembers it. Phosphor opens an SSH connection, starts
the panel on the Pi and forwards it through a **tunnel** into your browser. SSH asks for the password itself. The
panel stays bound to `127.0.0.1` on the Pi and is **not exposed to the network**. Keep the connection window open; end
with Ctrl-C. The Pi needs `phosphor` installed (.deb package) and a set-up BBS; on Windows the OpenSSH client is needed
(Settings, Apps, Optional features). If the BBS is not in `~/bbs` use `--dir PATH`.
