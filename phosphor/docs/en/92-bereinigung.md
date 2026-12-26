# Purge, expiry, IP lists

**Purge** (daily at `purge_time`; at once with `python3 -m phosphor purge`, sysop `S` → `B` → `P`, or the panel):
- **Messages:** maximum number and age per area (`M`, `E`); 0 takes `msg_max_messages` / `msg_max_age_days`, where 0 is unlimited. Deleted messages vanish after 7 days; unsent FidoNet messages stay.
- **Inactive accounts:** with `purge_inactive_days` > 0, only below `purge_inactive_below_level`, never sysops, system accounts or logged-in users.
- **Expiry:** an account can expire on a date; its level then drops. `new_user_expire_days` gives new accounts a trial period.

**IP lists** (`config/ip_blacklist.txt`, `config/ip_whitelist.txt`; one address or network per line, `#` comments, IPv4/IPv6, CIDR): the blacklist refuses on all services; the whitelist wins and also exempts from automatic bans and `max_per_ip`. Edit in sysop `S` → `I`, the panel or the files. To block whole countries use the setting `block_countries` (see the security page).
