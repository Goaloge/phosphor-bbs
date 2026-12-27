# Encryption: TLS and SSH

Telnet is unencrypted. For the internet there are two encrypted ways, both off by default.

**Telnet over TLS** (SyncTERM, NetRunner; no extra package, `openssl` only to create the certificate):

```bash
python3 -m phosphor cert --host my-bbs.example.org
```

Then set `"tls_port": 2325` and restart. The certificate is self-signed; put real ones in `tls_cert`/`tls_key`.

**SSH** (any SSH client; needs asyncssh, included in the Docker image):

```bash
pip install "asyncssh>=2.14"
```

Set `"ssh_port": 2222` and log in with BBS name and password: `ssh -p 2222 Sysop@localhost`. User `new` leads to registration without a password. Terminal sessions only: no commands, forwarding or SFTP. The host keys are created on first start (`config/ssh_host_key`, `ssh_host_key_rsa`, `ssh_host_key_ecdsa`): the BBS offers Ed25519, RSA and ECDSA, and also CBC ciphers behind the modern ones, so that older terminal programs such as SyncTERM can connect.

If you are reachable from outside, keep the Telnet port inside your local network.

## DNS blocklists

`dnsbl`, for example `zen.spamhaus.org`, several separated by commas. Listed addresses are rejected for Telnet, TLS and SSH, not for web, FTP, mail and BinkP. Only public IPv4 addresses are checked and the whitelist wins. If a list does not answer, the caller gets in. Each list learns your callers' addresses; observe its terms of use.

## Protection against attacks (since 0.38.0)

All settings are in the panel under Settings → "Benutzer & Anmeldung" (Users and login). They apply after a BBS restart and are **off by default**, so nothing changes until you want it.

**Ban after too many connections** (`conn_ban_count`, `conn_ban_window`): if an address connects more often than allowed within a few seconds, it is banned for `ban_minutes`, even without a login attempt. This catches programs that only knock and hang up. Mystic's default is 4 in 120 seconds. The whitelist is exempt, and so are connections from the BBS machine itself (`127.0.0.1`); the local login does not count. If you forward callers through a program on the same machine, limit them there.

**Time to log in** (`login_timeout`): callers who are not logged in after this many seconds are disconnected. Registration counts, so choose 120 to 300 seconds. This stops someone from holding a line without doing anything.

**Blocking countries** (`block_countries`): country codes like `RU, CN`. The address ranges per country live in `config/countries/` (`ru.zone` for IPv4, `ru.v6.zone` for IPv6, one range per line). Phosphor does not ship them and does not download them by itself. You fetch them with a command that loads freely available lists from ipdeny.com:

```bash
python3 -m phosphor countries ru cn --dir ~/bbs
```

If the list for a configured country is missing, the overview warns you and that country blocks nothing yet. Callers on a VPN or proxy appear from another country: this is a hurdle, not a wall. Blocked callers are turned away on Telnet, TLS and SSH, not on web, FTP and mail.

**Text for blocked callers:** if you create `config/blocked.txt` (plain text, ANSI allowed, up to 4 KB), blocked callers see this text instead of the default message, for example with your contact address. It applies to the blacklist, bans, countries and the connection ban.

**Program on IP ban** (`ban_command`): on every new ban Phosphor starts a program, without a shell; `{ip}` is replaced by the address. This puts the address in the computer's firewall too. Example for Linux/Raspberry Pi with `iptables`:

```
sudo iptables -I INPUT -s {ip} -j DROP
```

So that `sudo` does not ask for a password, the BBS user needs a rule for exactly this command (`sudo visudo -f /etc/sudoers.d/phosphor-ban`):

```
tb-303 ALL=(root) NOPASSWD: /usr/sbin/iptables -I INPUT -s * -j DROP
```

(Replace `tb-303` with the user the BBS runs as.) The firewall ban only ends after a reboot or by hand with `sudo iptables -D INPUT -s <address> -j DROP`; the ban inside the BBS ends after `ban_minutes`. The program is only started with real IP addresses, so a string from the network cannot inject anything.
