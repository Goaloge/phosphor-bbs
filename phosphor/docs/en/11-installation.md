# Installation and start

## Quick start

```bash
python3 -m phosphor init      # creates ./instance and asks for the sysop password (names: --name "My Box" --sysop Chief)
python3 -m phosphor run       # listens on port 2323
```

Call it with `telnet localhost 2323` (or SyncTERM/NetRunner/PuTTY in Telnet mode). New users type `NEW` at login.

Windows: `py -m phosphor init` / `py -m phosphor run`.

`init` **never** changes an instance that is already set up. If you pass `--name` or `--sysop` that differ from the stored values, it says so. Change them in the control panel or in `config/bbs.json`; an existing sysop account is not renamed.

## Optional packages
SSH (`asyncssh`) and ZModem (`lrzsz`) are optional. On a Mac double-click `Zusatzpakete installieren.command`. Details are on the page "Optional packages: SSH and ZModem".

## Docker

```bash
docker build -t phosphor .
docker run -d -p 2323:2323 -v phosphor-data:/data -e PHOSPHOR_SYSOP_PASSWORD=choose-a-password phosphor
```

## Configuration

`instance/config/bbs.json` holds name, port, languages, limits and ban times. Every field is described in the settings reference.
