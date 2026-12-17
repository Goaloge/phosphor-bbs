# Putting the BBS online

This page takes you step by step to a mailbox other people can reach from the internet.

## Which way suits you

| Way | Good if | Keep in mind |
|---|---|---|
| At home (Raspberry Pi, old computer) | you want your own hardware | router setup; not possible on every line |
| Rented server (VPS) | the BBS should always be reachable | monthly cost; you maintain a Linux server |
| Friends only (VPN) | only a small circle gets in | everyone needs the VPN software; nothing is public |

DOS doors need DOSBox-X on the machine running the BBS. Check first that there is a build for your server.

## 1. Secure it before opening

Do this **before** any port is open:

1. A long, unique **sysop password**: `python3 -m phosphor passwd Sysop`
2. **Limit login attempts:** `ban_after_fails` and `ban_minutes` (default 8 tries, 15 minutes), `max_per_ip` (default 3).
3. **New users:** `allow_new_users` on or off. To begin with use `newuser_password` (invited people only) or `email_verify` (needs a mail relay).
4. **Check uploads:** keep `upload_approval` on, optionally set `scan_command` to a virus scanner.
5. **Rights:** keep `new_user_level` low and check which doors and areas that level sees.
6. **Backups:** leave `backup_time` set and copy backups to another disk now and then.

Change settings in the control panel or in `config/bbs.json`, then restart the BBS.

## 2. Turn on encryption

Telnet sends **passwords in clear text**. On the internet also offer SSH or Telnet over TLS.

SSH (Raspberry Pi OS, Debian, Ubuntu):

```bash
sudo apt install python3-asyncssh
```

Then set `"ssh_port": 2222`. Callers connect with `ssh -p 2222 name@your-address`; the name `new` leads to registration.

Telnet over TLS:

```bash
phosphor cert --host my-bbs.example.org --dir ~/bbs
```

Then set `"tls_port": 2325`. With the archive package the command is `python3 -m phosphor` instead of `phosphor`.

## 3. Keep it running

### Raspberry Pi and Linux (systemd)

Create `/etc/systemd/system/phosphor.service`. Replace `pi` with your user name:

```
[Unit]
Description=Phosphor BBS
After=network-online.target
Wants=network-online.target

[Service]
User=pi
ExecStart=/usr/bin/phosphor run --dir /home/pi/bbs
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
```

```bash
sudo systemctl enable --now phosphor
```

State and messages:

```bash
systemctl status phosphor
```

```bash
journalctl -u phosphor -f
```

With the archive package set `WorkingDirectory=` to the unpacked folder and `ExecStart=/usr/bin/python3 -m phosphor run --dir /home/pi/bbs`.

### macOS

Turn off sleep in System Settings or start the BBS like this:

```bash
caffeinate -s python3 -m phosphor run --dir instance
```

After a reboot you start it again.

### Windows

In Task Scheduler create a task "At startup": program `py`, arguments `-m phosphor run --dir instance`, "Start in" the unpacked folder. Turn off sleep and allow Python in the Windows firewall.

## 4a. At home: set up the router

**Fixed address at home.** Let the router always give the BBS computer the same IP address (often called "DHCP reservation"), for example `192.168.178.50`.

**Test at home.** From another device:

```bash
telnet 192.168.178.50 2323
```

**Port forwarding.** Forward only these ports to the BBS computer:

| Outside | Inside | For |
|---|---|---|
| 23 or 2323 | 2323 | Telnet |
| 2222 | 2222 | SSH |
| 2325 | 2325 | Telnet over TLS |

Port 23 is the usual Telnet port and is probed by automated attacks far more often. 2323 gets less of that.

**Never forward the control panel.** It is meant for your own computer only.

## Does your line allow it?

Compare the IPv4 address your router shows as its internet address with the one a "what is my IP" site shows. If they differ, or the router address starts with `100.64` to `100.127`, you share the address with others (**CGNAT** or **DS-Lite**, common with cable and fibre). Then IPv4 port forwarding has no effect. Options:

- ask your provider for your own public IPv4 address
- use a rented server (see 4b)
- use a tunnel service that forwards raw TCP connections

With the default `"host": "0.0.0.0"` the BBS listens on IPv4 only.

## 4b. Rented server (VPS)

A small server with Debian or Ubuntu is enough.

```bash
sudo apt install ./phosphor-bbs_*_all.deb
```

```bash
phosphor init --dir ~/bbs
```

Set up the service as in step 3. Then the firewall; **allow your admin SSH first**, or you lock yourself out:

```bash
sudo ufw allow OpenSSH
```

```bash
sudo ufw allow 2323/tcp
```

```bash
sudo ufw allow 2222/tcp
```

```bash
sudo ufw enable
```

Reach the control panel on a server through an SSH tunnel, not an open port.

## 5. A name instead of a number

At home your internet address changes regularly. A **dynamic DNS service** gives it a fixed name; many routers update it themselves. With your own domain, create an A record pointing to your server.

## 6. Test from outside

Do **not** test from your own Wi-Fi, many routers behave differently there. Use a phone on mobile data or ask someone:

```bash
telnet my-bbs.example.org 2323
```

| What happens | Usual cause |
|---|---|
| Timeout | port forwarding or firewall missing, or CGNAT |
| "Connection refused" | BBS not running or wrong port |
| works at home, not outside | forwarding points to the wrong internal address |
| garbled characters | switch the terminal between CP437 and UTF-8 |

## 7. Web terminal (access by browser)

`"web_port": 8080` turns it on; at first it listens on the own computer only. For outside access put a reverse proxy with a real HTTPS certificate in front. See the page "Web terminal and dashboard". Do not forward the web port unencrypted.

## 8. Let people know

- list address, port and access types in BBS lists such as the Telnet BBS Guide
- introduce it in retro computing forums and groups
- recommend SyncTERM or NetRunner as terminal programs

## 9. Running it

- look at the log now and then (control panel → Log)
- block troublemakers; addresses go into `config/ip_blacklist.txt`
- optionally set `dnsbl`
- install new versions (page "Updating"), back up first

## Legal matters

Running a public mailbox means storing other people's data and being responsible for the files you offer. Depending on your country you may need a legal notice and a privacy statement. Offer only files and games you are allowed to pass on. This is not legal advice.
