# POP3, FTP, FileFix, QWK network

All **off** by default; passwords are accepted only over TLS or locally (`python3 -m phosphor cert`).

- **POP3:** fetch private mail; deletion on clean logout.
- **FTP:** `/<area>/<file>` and `/qwk/ID.QWK`, `ID.REP`; same rules as on the phone; passive only, no delete or rename.
- **FileFix:** link gets `filefix_password` and `filefix_allow`; netmail to `FileFix` with `+AREA`, `-AREA`, `%LIST`, `%QUERY`, `%HELP`.
- **QWK hub:** enable FTP, create an account per node and list it in `qwk_net_accounts`; posts appear as `name@account`.
- **QWK node:** `config/qwknet.json`, then restart or `python3 -m phosphor qwk-poll`:

```json
{"hubs": [{"id": "HUBID", "host": "hub.example.org", "port": 2121, "tls": true, "verify": true,
           "user": "mynode", "password": "…", "poll_minutes": 60, "areas": {"1": "general"}}]}
```

`verify: false` only for self-signed certificates. The first poll sends only new posts. The file holds a password in clear text.

## Anonymous FTP

With `ftp_anonymous` one can log in as `anonymous`: download only, and only from file areas whose read and download level is 0 (without an access expression). Without such areas nothing is visible. Limits and ratio do not apply, connection limits do.

## STARTTLS

With a certificate present and `pop3_tls` off, the server offers `STLS`; after it, logging in from outside is allowed. NNTP offers `STARTTLS` the same way (with `nntp_tls` off).
