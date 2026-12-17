# Web terminal and dashboard

`"web_port": 8080` (off by default), bound to `web_host` (`127.0.0.1`).

- `http://localhost:8080/`: terminal in the browser with its own ANSI emulator, no external libraries.
- `http://localhost:8080/admin`: sysop dashboard (statistics, kick, broadcast, plugins, lock users), audit-logged.
- For outside access put a **reverse proxy with TLS** in front (WebSocket path `/ws`) or use `web_tls`. The dashboard refuses unencrypted remote logins. Behind a proxy all visitors share its address, so per-IP limits apply jointly.
