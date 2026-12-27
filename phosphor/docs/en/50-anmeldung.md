# Login and new users

## Login and new users

Set all of this in the panel under "Benutzer & Anmeldung" or in `config/bbs.json`.

- **Close registration:** `allow_new_users: false`. Typing `NEW` then shows `screens/closed.ans` (create it in your theme) or a default text.
- **System password** (`system_password`): asked before every Telnet, TLS and web login, not over SSH. Three tries, failures count towards the IP ban. **New-user password** (`newuser_password`): registration only. Both are stored in clear text in `bbs.json`.
- **Menu before login** (`matrix_login`): log in, new user or quit.
- **Password policy:** `pw_require_upper` (upper and lower case), `pw_require_digit`, `pw_require_symbol`, plus `min_password`, for registration and password changes. `pw_max_age_days` expires passwords: a new one must be chosen at the next login (three tries, otherwise hang-up; the old one cannot be reused). Passwords set by the sysop or reset with `passwd` count as expired as soon as expiry is on. During registration, a rejected or mistyped password only repeats the password prompt (five tries, an empty entry cancels). Before asking for a new password the BBS shows what it needs.
- **Registration questions:** `reg_fields` from `real_name, email, location, address, phone, birthdate, gender`; `reg_required` for mandatory ones (three tries, otherwise abort). E-mail, phone, birth date (`YYYY-MM-DD` or `DD.MM.YYYY`) and gender (m/f/x) are checked. The same fields appear when editing the profile. Real name and birth date are fixed once entered; only the sysop can change them in the backend (Users). `min_age` requires the birth date and turns younger people away.
- **Own questions:** up to three with `reg_question1` to `reg_question3` (panel → Einstellungen), 70 characters at most, for example `How did you find us?`. A leading `*` makes the answer required, empty means off. Answers (up to 60 characters) appear in the BBS user administration and in the notice to the sysop. They are only asked at registration and are deleted with the account.
- **Banned names and addresses:** `config/banned_names.txt` and `config/banned_emails.txt` (patterns with `*` and `?`, one per line, `#` comments). Edit them in the panel under tools. A lone `*` is ignored so nobody locks everyone out. Applies to self-registration and the profile address, not to accounts the sysop creates.

## E-mail confirmation

`email_verify` is off by default and needs `relay_host` and `relay_from`; otherwise it has no effect.
- The address becomes mandatory. The new account gets only `verify_level` (default 5) and then a six-digit code by mail. Entering it grants `new_user_level`. Enter postpones it; the profile (`B`) does it later, and the BBS reminds at every login.
- The code is valid `verify_minutes` (30), dies after 5 wrong entries and is stored only as a hash, never logged. New codes (`R` or profile `B`): at most `verify_daily` (5) per account and day, 60 seconds apart; failed attempts count.
- Only an account still at exactly the starting level is promoted. Someone the sysop raised keeps the level. A changed address is unconfirmed again, the level stays.
- Existing accounts count as confirmed after the update. The sysop can set the flag by hand on the user.
- The mail is sent in the account's language. The address is strictly checked before anything is sent.

## Other login features

- **Notifications:** `notify_sysop_new_user` mails up to five sysops with name, e-mail, place and origin; `welcome_mail` greets the new user.
- **Multiple logins:** `max_logins_per_user` (0 = unlimited). Sysops are exempt; also applies over SSH.
- **Failed attempts:** after calls with wrong passwords the next successful login shows a warning.
- **Invisible:** sysops hide from normal users in the online list with profile `V`; other sysops see them marked.
- **Extra account fields:** address, phone, birth date, gender and a sysop note (panel only). Removed when the account is deleted.

## Forgotten password

With `password_reset` on (plus `email_verify`, `relay_host`, `relay_from`) the caller enters `?` at the password prompt, receives a code by mail and sets a new password.

- Only accounts with a confirmed address; never sysops (level 200 and up). For them there is `python3 -m phosphor passwd NAME`.
- The messages are the same for every name, invented ones too.
- The waiting time, daily limit and expiry of e-mail verification apply.
- Accounts from before verification existed count as confirmed although their address was never checked.
- Whoever can read a user's mailbox can take over the BBS account this way.

## Registration questions

In the control panel under **Einstellungen → Benutzer & Anmeldung** you tick **ask** and **required** per item. Handle and password are always asked. The name is asked as first and last name, which networks with real-name rules need. Personal settings can be asked too: theme, screen size, transfer protocol, menu bar, full-screen or line editor, subject list, date format and taglines. Callers change editor, subject list and date format under "edit profile" if they are asked; the sysop at any time on the user.

## Groups for new users

**Einstellungen → Benutzer & Anmeldung → groups of new users:** names from the "Gruppen" tab, comma separated. They apply at registration and when creating users in the control panel.

## Promotion through use

1. In the **Stufen** (levels) tab enter requirements per level: calls, messages, uploads, days. All given ones must be met. Levels without a requirement are never granted automatically. Optionally a group to add and a note.
2. Under **Einstellungen → Benutzer & Anmeldung** switch promotion on and choose the **highest reachable level** (default 50). Sysop levels from 200 are never reachable.
3. Promotion happens at login. The caller sees the new benefits and gets them as a private message. Nobody is demoted. Locked, expiring and unverified accounts do not rise.

Callers see the rank table with the menu command **ranks**, which you can place on any menu item.

## Points

Switch "award points" on under **Einstellungen → Benutzer & Anmeldung**. Points are given for a day with a call, every 10 minutes online, new messages read and written, uploads, downloads, oneliners, poll votes and the first game of the day; values are configurable, 0 disables an action. A daily maximum prevents farming. In the **Stufen** tab a number of points can be a promotion requirement. Callers see their score in the profile and in the rank table (**ranks**). The sysop can change points on the user.

## Info texts at login

Create any number of notices under **Info-Texte** in the control panel. For each one:

- **Content:** typed text (colour codes like `|15` work) or an ANSI file from the screens, or both (file first).
- **Show at login:** disabled texts stay stored.
- **How often:** every call, once a day, or once until you change title, text or file.
- **From level** and **from/to date:** who sees it and when.

Use the arrows to change the order. Long texts are paged. Then **save**; no restart needed. The menu command **infotexts** lets callers read them again. The fixed screens `login1` to `login9` keep working.

## E-mail to the sysop

Under **Settings → Users & login → E-mail reports**:

- `report_email`: your address. Outgoing mail (`relay_host`, `relay_from`) must be set up.
- `notify_email_new_user`: e-mail on every new registration with handle, place and connection. No e-mail address, real name or IP.
- `report_days`: statistics every N days (7 = weekly): calls, new users, new messages and files, pending approvals, busiest boards, free space. The first mail is sent right after switching on.

## Push to your phone (ntfy)

1. Install the **ntfy** app (iPhone or Android) and subscribe to a topic with a long random name.
2. Under **Settings → Users & login → Push notifications** set `ntfy_url` to `https://ntfy.sh/<your topic>`.
3. Choose what is reported: `push_login`, `push_new_user`, `push_page`.

A topic has no password: whoever knows the name can read it. Only handle, connection type and time are sent. Sysop logins are not reported. If somebody pages the sysop while nobody is available, you still get a push.
