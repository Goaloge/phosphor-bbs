# MRC chat with uMRC

Since 0.53.0 a door can get a **socket handle** (`"socket": true`, see Setting up doors). This lets **uMRC**
(codefenix-dev/uMRC, MIT licence) run: the client for the **Multi-Relay Chat network (MRC)**, where hundreds of boards chat
in shared rooms. uMRC has two programs:

- `umrc-bridge` keeps **one** permanent, encrypted connection to the MRC server (default `na-multi.relaychat.net`, port 5001).
  It must always be running or the chat will not start. The server accepts only one connection per board.
- `umrc-client` is the door the caller starts. It talks to the bridge through a port on the same machine.

Do **not** open ports 5000/5001 in the router: the bridge only calls out.

## Setting up (Raspberry Pi, Linux arm64)

1. Create a folder and download the package from `https://github.com/codefenix-dev/uMRC/releases` (`umrc-109-linux-arm64.tar.gz`),
   for example unpacked to `~/bbs/doors/umrc`.
2. Enter your board's details: `./setup` (key 1). Accept server, encryption and port with Enter, then BBS name, software (for
   example "Phosphor BBS"), telnet address with port, sysop name and a short description. Everyone in chat sees these in the list
   of boards. They are stored in `mrc.cfg`.
3. Set up the bridge as a service (`/etc/systemd/system/umrc-bridge.service`, `WorkingDirectory` = the uMRC folder, `ExecStart` =
   `umrc-bridge`, `Restart=always`) and start it with `sudo systemctl enable --now umrc-bridge`. After changing `mrc.cfg`
   restart the service. When it runs, `mrcstats.dat` holds one line with boards, rooms and users.
4. Add the door to `config/doors.json` (or in the panel under Doors):

```json
{"key": "C", "name": "MRC Chat (Multi-Relay Chat)", "level": 10, "socket": true, "encoding": "cp437",
 "command": ["/home/pi/bbs/doors/umrc/umrc-client", "-D", "{door32}"], "cwd": "/home/pi/bbs/doors/umrc", "max_minutes": 120}
```

`cwd` must be the uMRC folder, otherwise the client says "Invalid config. Run setup". On first start uMRC asks every caller for a
chat name and a few settings (folder `userdata/`).

## Addresses in the MRC directory
What you enter in `setup` for Telnet and SSH shows other callers the way to your BBS. Write the name exactly as it resolves on the internet (for example `…ddns.net`, not `…ddns.org`) with the matching port (Telnet 2323, SSH 2222). Check it first with `dig +short A your.name`. The fields come in this order: name, platform, web, Telnet, SSH, sysop, description. One input too many or too few shifts all the following ones; the summary at the end of `setup` shows what was saved. After a change, restart the bridge (`sudo systemctl restart umrc-bridge`).

## In the main menu instead of the games list

Chat is not a game. So **hide** the door and add a menu entry instead:

1. In `config/doors.json` set `"hidden": true` on the door (in the panel: Doors, switch off "show in menu"). The games list no longer shows it.
2. In the panel under **Menus** open the main menu, add a new entry (for example key `C`, text "MRC Chat") and in "Action" use **Choose action …** to pick the action `door` with the parameter `C` (the door's key). By hand: `door:C`.

A hidden door can still be started this way. The door's level and groups still apply.

## Troubleshooting

- **Door ends at once with code 1:** the ready-made Linux program is built against a very new system library (`GLIBC_2.42`).
  Raspberry Pi OS (Debian 13, glibc 2.41) cannot start it. Fix: build the client from source (no `sudo`, only `build-essential`):
  download the source of that version, and in `umrc-client/` run
  `cc main.c func.c ../common/common.c -o umrc-client -pthread -L ../lib/odoors/linux-arm64 -lODoors`, then copy the result over
  the supplied `umrc-client`. Building the bridge yourself needs `libssl-dev`, but the supplied one ran unchanged here.
- **"Unable to read door information (drop) file":** uMRC detects the format by file name. Phosphor passes `DOOR32.SYS`.
- **Chat does not start, bridge offline:** look at `systemctl status umrc-bridge` and `journalctl -u umrc-bridge`. Only one bridge
  per board, and do not start a second MRC client from other software.
