<!-- anrufer -->
# Caller's guide

## Connecting and logging in
1. Connect by Telnet, TLS, SSH or the web terminal. SyncTERM is recommended.
2. Pick your language. Character set and colours are usually detected, otherwise you are asked (UTF-8, CP437 or ASCII).
3. Enter your handle and password. New users type `NEW`.

After login the BBS shows new messages, mail, files and polls. A **required poll** must be answered first.

## Operating the BBS
- Choose a menu item with its **key** or with the **arrow keys** and Enter.
- `?` redraws the screen.
- In long lists: arrows, page up/down, home/end, or a number and Enter. `Q`, Esc or left arrow goes back.
- At "press a key" any key will do.

## Main menu
- `M` messages, `E` private mail, `F` files, `C` chat, `G` doors and games
- `O` one-liner wall: short sayings for everyone
- `W` who is online, `L` last callers, `T` top lists
- `N` short message to someone who is online
- `V` polls, `B` BBS list, `R` rules, `H` this help
- `P` your profile, `Q` log off

## Calling on when you log off
If the sysop has set up the call-out screen, the BBS list appears after `Q`: **Enter** calls the selected BBS by telnet (asks first, `Ctrl-]` brings you back), `Z` returns to the main menu, `Q` or Esc hangs up. It only appears if you are allowed to dial and the list has entries.

*For the sysop:* switch on "allow dialling" for the BBS list in the backend and put `dialout` into the on-enter field of the `logoff` menu. Your own header screen is called `head_dialout`. To remove it again, empty that field and save; `Q` then hangs up directly.

## Messages
- The message list shows subject, from, to and date; if something is too long, the whole selected line (subject, from, to) scrolls. Replies carry "Re:". A star in front means unread (since 1.0.57; the sysop sets the sign under display settings).
- `A` browse areas. While reading you can page, reply, write, list (`L`), jump to a number (`J`) and delete your own posts (`D`). Replies are linked: above a message it says what it answers; `O` jumps to the original, `E` to the first reply to it and `X` to the next reply to the same original.
- `N` reads all new messages area by area.
- `K` quick scan: all new messages as a list. A number reads, `M` marks all read. If you read a newer one before an older one, it stays marked new.
- `B` chooses which areas are scanned. New areas are included automatically.
- `F` full-text search in subject, body and sender.
- `D` / `U` / `S`: download offline mail (QWK), upload replies, choose areas.
- `T` FidoNet netmail (private mail into the net; an interrupted text is only offered again when writing mail), `L` search the nodelist (name, sysop, city or address; `*` and `?` as wildcards, e.g. `21:*`; Enter pages, `Q` quits), `I` internet e-mail (only if set up). Every hit shows its network (since 1.0.52).

## The editor
With ANSI a full-screen editor opens. It wraps lines itself. **Esc** shows the commands: save, abort, quote, delete line. Without ANSI you get the line editor: `/S` saves, `/A` aborts, `/L` lists, `/D 3` deletes line 3.

If the connection drops while you write, the BBS offers the text again next time.

## Private mail
With ANSI and lightbar menus you pick a message with the arrow keys: **Enter** reads, `W` writes, `S` shows sent mail, `D` deletes (asks first), `Q` goes back. A number plus Enter works too. Without lightbar you type the number. Sent mail can be retracted while unread.

## Files
- `A` areas, `N` new files, `S` search, `M` all files as a master list
- `L` download the complete list as `FILES.ZIP`: one text file per file area, plus `FILES.TXT` with everything
- `B` download queue: `A` in any list adds files, here they are fetched in one go.
- In file lists: space marks, `D` downloads, `V` previews text, `Z` shows archive contents.

**Transfer:** Zmodem is most convenient, Ymodem and Xmodem work too. An upload usually becomes visible only after the sysop approves it.

## Chat
`/who` who is there, `/rooms` rooms, `/join room`, `/me does something`, `/msg name text` private, `/page` calls the sysop (possibly only at certain hours), `/quit` leaves.

## Your profile
- `I` view data, `E` edit, `P` password, `L` language
- `S` signature appended to your messages
- `Z` tagline: a random line under your messages
- `T` time bank: save unused minutes
- `M` menu mode (lightbar, hotkeys only, key + Enter)
- `G` screen size, `R` default transfer protocol, `D` change theme
- `X` ignore a sender: you no longer see their messages and mail
- `B` confirm your e-mail address

## Who is coming online?

When someone logs on, the others see a line at the top of the screen. Users inside a door (or without ANSI) get it at the next menu. Invisible users are only announced to sysops; you are not told about people you ignore (since 1.0.53).

## Lightbar in all menus

Wherever items are shown in [square brackets] you can also pick them with the arrow keys: **left/right** in command lines, in lists such as the door menu also **up/down**. **Enter** chooses the highlighted item. The keys work as before. When reading messages, up/down go to the previous and next message. With a menu mode without lightbar in your profile you get no bars.

In the area list (lightbar) press `W` to write into the marked area; `W` also works in the message list (since 1.0.28).

An empty area shows the screen `msg_empty`. Edit it in the ANSI editor, which groups pictures by topic; `|XN` inserts the area name (since 1.0.29).
