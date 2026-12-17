# Sysop daily work

Most tasks work in the control panel **or** in the BBS sysop menu (main menu `S`).

## Check or promote a new user
1. Panel → Benutzer (or `S` → `U`).
2. Pick the user, change the level, save. It applies immediately.

## Lock someone out
Pick the user → lock. Logged-in users are disconnected within seconds. Against an address use the IP blacklist (`S` → `I`).

## Reset a password
On the user in the panel, or with the panel stopped `python3 -m phosphor passwd <name>`.

## Create an area
1. Panel → Bereiche → messages or files.
2. Create a folder if you like, then the area with tag and name.
3. Set read, write, download and upload levels; groups or an access expression if needed.

## Approve uploads
`S` → `P`. The panel warns about pending uploads.

## Add files in bulk
Copy them into the area folder and use `S` → `E`. Do a dry run first.

## Create a poll and make it required
`S` → `V` → `N`, enter question and answers. Then `P` with its number. `C` closes, `R` shows results, `D` deletes.

## Mail everyone
Private mail → `A`, optional minimum level, subject and text, confirm.

## Watch and help
`S` → `N` → `S` → node number shows what the caller sees. `T` takes the keyboard, Ctrl-C returns it. Everything is audit-logged. Disable with `spy_enabled`.

## Set up a DOS game
Panel → Doors → "DOS-Spiel installieren". See "Doors".

## Daily, weekly, now and then
- **Daily:** look at the overview (warnings, pending uploads).
- **Weekly:** skim `audit.log` and `bbs.log`.
- **Now and then:** copy a backup to another device and try a restore on a copy.
