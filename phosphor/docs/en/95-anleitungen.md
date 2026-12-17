# Short how-tos

## Add your own info page to the main menu
1. Create `instance/themes/default/screens/faq.en.ans` (plain text with colour codes), and `faq.de.ans` if needed:

```
|CL|14Frequently asked questions|07

Hello |UN, welcome to |BN.
```

2. Panel → Menüs → `main` → new item: key `I`, text "Info", action `show:faq`.
3. Save. The running BBS picks it up without a restart.

## A private board for a group
1. Sysop menu `S` → `G`: create group `regulars`, add members with `A`.
2. `S` → `M`: create the area, then `G` and enter `regulars`.
3. Check with a test account that is not a member: the area must not appear.

## A menu item for weekends only
Give the item the access expression `w6-7`. More examples: `s50` (level 50 and up), `p3 a30` (three approved uploads and 30 days old). `S` → `A` shows who matches.

## New users only after e-mail confirmation
1. Settings → E-mail: `relay_host`, `relay_port`, `relay_user`, `relay_password`, `relay_from`.
2. Settings → users: `email_verify` on, `new_user_level` 20, `verify_level` 5.
3. Give areas meant for confirmed users read or write level 20.
4. Walk through it with a test account.

## Uploads with a ratio
Set `ratio_enabled` on, `ratio_factor` 3 and `ratio_start_mb` 10. Someone who uploads 1 MB and gets approved may download 3 MB. Mark a newcomer area as free.

## Your own little door
1. `instance/doors/hello.py`:

```python
name = input("What is your name? ")
print("Hello", name)
input("Enter ... ")
```

2. Add to `config/doors.json` (use the path to your instance):

```json
{"key": "H", "name": "Hello", "command": ["{python}", "/path/to/instance/doors/hello.py"]}
```

3. Main menu `G` → `H`.

## Put the BBS on the internet safely
1. `python3 -m phosphor cert --host your.domain`, then `tls_port` 2325.
2. Optionally SSH (`ssh_port` 2222).
3. Open only the encrypted ports in your router.
4. Check `allow_new_users`, the password policy and `ban_after_fails`.
5. Copy backups to a second device.

## Move to another computer
1. `python3 -m phosphor backup`, copy the archive from `data/backups/`. File areas are included only with `backup_files`.
2. Install Phosphor on the new machine and run `python3 -m phosphor restore <archive>` with the BBS stopped.
3. Copy file folders outside the instance yourself.
