# Ratios and groups

## Ratios

With `ratio_enabled` downloads from file areas cost credit earned by uploading. The credit is a byte account.
- Everyone starts with `ratio_start_mb` (default 5 MB). An approved upload earns size × `ratio_factor` (default 2). It counts only after the sysop's approval.
- A download is allowed only if the credit covers the whole selection, and is charged for what was really sent. An aborted transfer costs nothing.
- Free for sysops (200+), exempt users, members of exempt groups and file areas with free downloads. The factor comes from the user, else the highest of their groups, else the default.
- With ratios off nothing is charged but uploads still collect credit, so you can switch it on later. All values can be changed in the sysop menu.
- The balance is in the profile (`P` → `I`) and above the file area list. Nothing is taken back if the sysop deletes an approved file.
- Only file areas are affected; QWK, messages and networks are free.

## Groups

Sysop menu `G`. A group has a name (letters, digits, `-`, `_`) and optionally a ratio factor, exemption, extra minutes and extra download MB per day. Extras add up across groups and apply only if the daily limit is set at all.
- **Members:** in the group (`A` add, `V` remove) or on the user (`G`, `+name` or `-name`).
- **Access:** message and file areas can be restricted to groups; then only members with sufficient level see and use them (sysops see everything), in menus, search, newscan, QWK and NNTP.
- **Doors:** `"groups": ["Gamers"]` in `config/doors.json`.
- On the user the sysop also sets credit (`C`, ± MB), own factor (`R`) and exemption (`E`).
- Not included: groups on menu items (use ACS there) and for chat rooms.
