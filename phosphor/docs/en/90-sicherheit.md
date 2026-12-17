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

Set `"ssh_port": 2222` and log in with BBS name and password: `ssh -p 2222 Sysop@localhost`. User `new` leads to registration without a password. Terminal sessions only: no commands, forwarding or SFTP. The host key is created on first start (`config/ssh_host_key`).

If you are reachable from outside, keep the Telnet port inside your local network.

## DNS blocklists

`dnsbl`, for example `zen.spamhaus.org`, several separated by commas. Listed addresses are rejected for Telnet, TLS and SSH, not for web, FTP, mail and BinkP. Only public IPv4 addresses are checked and the whitelist wins. If a list does not answer, the caller gets in. Each list learns your callers' addresses; observe its terms of use.
