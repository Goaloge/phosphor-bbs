# Phosphor and Mystic: where is what

This page helps when you come from Mystic or compare both. On the left the place in Mystic, on the right the one in Phosphor.

| Mystic | Phosphor |
|---|---|
| Configuration → General Settings | Panel → Settings (name, sysop, start menu, theme, idle time, page hours) |
| Configuration → Login/Matrix Settings | Settings → "Benutzer & Anmeldung": `matrix_login`, `login_attempts`, `login_timeout`, `system_password` |
| Configuration → New User Settings 1 and 2, Optional Fields | Settings → "Benutzer & Anmeldung": `allow_new_users`, `new_user_level`, `reg_fields`, probation |
| Configuration → User Password Policy | Settings: `min_password`, `pw_require_*`, `pw_max_age_days` |
| Configuration → File Base / Message Base Settings | Settings → "Dateien" and "Limits & Ratios"; per area under **Areas** |
| Editors → Security Level Editor | **Levels** (since 0.39.0): minutes, downloads, messages, calls per day, ratio, time bank, start menu per level |
| Editors → User Editor | **Users** |
| Editors → Message / File Base Editor, Group Editor | **Areas** with a folder tree |
| Editors → Menu Editor, Theme/Prompt Editor | **Menus**, **Texts** and themes |
| Editors → Archive Editor | setting `archivers` |
| Editors → Event Editor | Tools → **Events** (`events.json`) |
| Servers → Configure Servers | Settings → "Zugänge": a service is on when its port is set (0 = off); the overview shows "Reachable at" |
| Servers → Edit IP Denylist / Allowlist | Tools → IP blacklist and whitelist, plus `dnsbl` |
| Servers → Edit Country Blocking | setting `block_countries` (since 0.38.0), lists with `phosphor countries` |
| Servers → Auto IP Ban | `conn_ban_count` and `conn_ban_window` (since 0.38.0) for connections, `ban_after_fails` for failed attempts |
| Servers → Logging Options | Log in the panel; level, size and number of files are adjustable (since 0.41.0) |
| Networking → Echomail Addresses | `address` and `networks` in `ftn.json` (several networks with their own address) |
| Networking → Echomail Nodes | `links` in `ftn.json` (passwords, AreaFix, TIC, FREQ, routing, poll interval) |
| Networking → Echomail Groups | `group` per echo and `@GROUP` in `areafix_allow` |
| Other → ANSI Editor, Text Editor, View Log Files | **ANSI editor**, **Texts**, **Log** |
| Other → Bad User Names / E-mails | files `config/banned_names.txt` and `banned_emails.txt` (see "Login") |

## What Phosphor does differently

- **One panel instead of terminal menus:** everything is in the browser or the app window, with validation before saving.
- **One folder:** the whole BBS (settings, database, files) lives in one instance folder and moves with a backup.
- **Services by port:** there is no table with "Active" switches; a service runs when its port is set.
- **Levels are numbers:** rights hang on levels, groups and access expressions (`s20`, `g:vips`).

## What Phosphor does not have (yet)

RLogin, FTP as a way to a link, custom protocols, IPv4/IPv6 per service, access flags, anonymous areas (real names are required per network, not per single area). This is deliberately kept small and may come later.
