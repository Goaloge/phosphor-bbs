# Administration in the sysop menu

Main menu `S`, everything in the running BBS:

| Key | Function |
|---|---|
| `U` | users: level, lock (disconnects at once), password reset, time and download limit, delete (anonymised) |
| `M` / `F` | message and file areas: create, rename, levels, delete empty ones |
| `P` | approve uploads |
| `N` | nodes: who is where, kick, broadcast (appears at the next menu) |
| `C` | settings, saved live (host, port and external commands only in the file) |
| `T` | statistics |
| `L` | BBS log and audit log |
| `B` | run backup and maintenance now |

Every action is written to `data/logs/audit.log`.
