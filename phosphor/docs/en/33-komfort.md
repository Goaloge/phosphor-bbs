# Signature, search, polls, BBS list

- **Auto signature** (profile `S`): up to `signature_lines` lines of 70 characters, appended to messages and mail written in the editor.
- **Sent mail** (mail `S`): status read/unread/deleted; remove from your list or **retract** while unread. Latest 100.
- **Time bank** (profile `T`): deposit unused minutes, withdraw another day, up to `timebank_max_minutes`.
- **Message search** (messages `F`): only areas you may see, at most 100 hits of the latest 20000 messages; read markers stay untouched.
- **Voting booth** (main `V`): 2 to 10 answers, one anonymous vote. Results after voting, for closed polls, or with `0`. Sysops manage polls under `V` in the sysop menu. At most 50 open polls.
- **BBS list** (main `B`): with ANSI the list is a lightbar in a frame: arrows and Page Up/Down move the bar, Enter opens the entry card, `A` suggests, `S` searches, `C` clears the search, `Q` goes back. The header above (`head_bbslist`) and the card (`bbs_detail`) are screens of the theme and can be changed in the ANSI editor; in `bbs_detail` the BBS fills in `|XN` name, `|XH` address, `|XP` port, `|XS` sysop, `|XW` software, `|XD` info and `|XA` added by. Without ANSI the classic list stays: page (`N`/`P`), search (`S text`), details by number, suggest (`A`) from `bbslist_level`. With `bbslist_approval` entries wait for the sysop (`K` in the sysop menu). The BBS **never** calls those addresses by itself. **Dialling** (`D` in the lightbar, `D<no.>` in the classic list) works only with `bbslist_dial` (default: off) and from the level `bbslist_dial_level`: the BBS asks first, then connects the caller by telnet and brings them back with Ctrl-]. Only public addresses are dialled; host names that point to internal addresses (192.168.x.x, 10.x, localhost and so on) are blocked so the list cannot be a stepping stone into your home network. The connection comes from your BBS address; SSH targets do not work. Every call is in the audit log.
- **Personal settings** (profile `M`, `G`, `R`): menu mode (lightbar + hotkeys, hotkeys only for screen readers and slow lines, or key + Enter), screen size (width 40–200, height 10–100, 0 = automatic) and default transfer protocol (Zmodem if `sz`/`rz` exist, Ymodem batch, Xmodem-1K, Xmodem-CRC, or ask).

## Taglines

A tagline is a short saying under a message, e.g. `... Disk full, coffee empty.`

**Callers:** profile → `Z` turns it on or off. Every new message and mail from the editor then gets a random line after the signature.

**Sysop:** the lines live in `config/taglines.de.txt`, `taglines.en.txt` and so on (by the caller's language); `config/taglines.txt` serves languages without their own list. One per line, at most 70 characters, `#` starts a comment. Edit them in the panel under Werkzeuge → Taglines. The list starts empty. Changes apply at once. Own `menus.json` files need the item `set_tagline`.

## Top lists as a file

```
python3 -m phosphor toplists --dir instance
```

Writes the lists to `themes/<theme>/screens/toplists.ans` (or to `--out`), with `--lang de|en`. Show them with the menu action `show:toplists`. They hold only what a new user may see and change only when you run the command again; run it regularly, for example from cron.

## Mouse

With `mouse` on (default: off) menu entries can be clicked if the terminal reports the xterm mouse. Active in menus only; hold Shift to select text.

## Spell check

In the full screen editor `ESC` then `P`, or `Ctrl-P`: the cursor jumps to the next unknown word. The word list is `config/words.en.txt` or `words.de.txt` (one word per line, UTF-8). For English `/usr/share/dict/words` is used otherwise. No German list is included. There are no suggestions.

## New mail at login

If unread private mail is waiting, the BBS asks after the summary whether you want to read it right away. Enter or `Y` shows the new mails one after another, oldest first; `N` skips this and the mail stays unread.
