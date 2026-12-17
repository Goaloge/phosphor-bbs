# Optional packages: SSH and ZModem

Phosphor runs without further packages. Two functions need something extra:

| Package | for | without it |
|---|---|---|
| `asyncssh` | calling over SSH | Telnet (also with TLS) and web keep working |
| `lrzsz` (`sz`, `rz`) | file transfer with ZModem | Xmodem and Ymodem are built in and always work |

## Installing on a Mac
1. Open the Phosphor folder in Finder.
2. Double-click **`Zusatzpakete installieren.command`**. A terminal window opens.
3. Answer the questions (they are in German): `j` = yes, Enter = no.
4. Restart the BBS.

If macOS refuses to open it (unidentified developer), right-click the file and choose **Open**.

## What the script asks
- **asyncssh:** loaded from the Python package index PyPI for your user account only, no password.
- **Homebrew:** only if missing. Its official installer comes from the internet and needs your admin password. You type it in the terminal yourself; nothing is shown while typing. This takes a few minutes.
- **lrzsz:** then installed with Homebrew.

At the end it shows what is ready. You may run it as often as you like; present packages are not installed again.

## Linux and Raspberry Pi
```
bash "Zusatzpakete installieren.command"
```
There `lrzsz` is installed with `apt-get` and asks for your `sudo` password. Without `apt-get` use your system's package manager. There is no such script for Windows.

## Switching on
- **SSH:** panel → Einstellungen → set `ssh_port`, for example `2222`, and restart. `0` means off.
- **ZModem:** nothing to set; callers can choose it after the restart.

## If it does not work
| Sign | Remedy |
|---|---|
| "python3 nicht gefunden" | install Python 3.9 or newer |
| pip reports "externally-managed-environment" | the system forbids pip installs; use its package `python3-asyncssh` |
| Homebrew was not installed | read the message in the window, instructions on brew.sh |
| ZModem missing although installed | restart the BBS; `sz` and `rz` must be in the search path or in Homebrew's folders |

## How far it is tested
The script was run on a Mac without installing. Installing Homebrew and `lrzsz` and the Linux part have not been tried.
