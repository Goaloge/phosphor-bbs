# Gateways: NNTP and e-mail

All off by default. `gateway_domain` forms addresses and message IDs.

**NNTP:** `"nntp_port": 1119` turns every message area into the newsgroup `bbs.<area>` for Thunderbird, slrn and others. Login only over TLS (`nntp_tls`) or locally; `nntp_anonymous` allows reading public areas. The sender is always the account. 5 connections per IP, 40 in total. With a certificate and without `nntp_tls`, `STARTTLS` works too.

**SMTP reception:** `"smtp_port": 2525` accepts mail for `handle@gateway_domain` (spaces as dots) into private mail. No relaying, **no STARTTLS, SPF or DKIM**: put a real mail server in front for the internet.

**Sending:** with `relay_host`, `relay_user`, `relay_password`, `relay_from`, users from `email_level` send with `I`, `email_daily` per day. The relay password is stored in clear text.
