# Offline mail with QWK

In the message menu `D` downloads `PHOSPHOR.QWK` (BBS ID from `qwk_id`), `U` accepts the `.REP` reply file, `S` chooses areas. The packet holds unread messages of the chosen areas (conference = area number) and unread private mail (conference 0), at most `qwk_max_messages`. They count as read only after a successful download.

- Classic format: 128-byte blocks, subjects up to 25 characters.
- The sender of an uploaded reply is always the logged-in user; rights, daily limit and size are checked, oversized or malicious packets are rejected.
- Not tested with real readers such as MultiMail or SlyMail.

## QWKE

The packet holds `TOREADER.EXT` and `DOOR.ID`. Recipient, sender and subject longer than 25 characters appear in full as `To:`, `From:`, `Subject:` at the start of the text; replies with such lines are honoured.
