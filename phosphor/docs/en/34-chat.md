# Chat

Main menu `C`: rooms in memory, no history. Commands: `/who`, `/rooms`, `/join <room>`, `/me <text>`, `/msg <user> <text>` (private), `/page` (calls sysops who are online, at most every 2 minutes, possibly only during `page_hours`), `/quit`. Sysops can `/kick <user>` back to `main`. Flood protection and length limits are built in; pipe codes are not interpreted.

## The commands

| Command | Effect |
|---|---|
| `/who` | who is in the chat |
| `/rooms` | which rooms exist |
| `/join room` | change or open a room |
| `/me text` | describe an action, e.g. `/me gets coffee` |
| `/msg name text` | private message |
| `/page` | call the sysop |
| `/kick name` | sysop only: back to room `main` |
| `/quit` | leave the chat |

## Rooms
Rooms need not be created: `/join tech` takes you there. The chat keeps no history.

## Paging the sysop
To talk to the sysop, press `Y` in the main menu or type `/page` in the chat. The **sysop chat** opens: a split-screen window, the sysop types at the top, the caller at the bottom. Every key reaches the other side at once, `Esc` ends the chat. Terminals without ANSI or with a very small window get a simple line view.

**How the sysop learns about the page:**
- At once a coloured banner appears on the top line of the screen (“alice is paging the sysop: main menu, key Y”), with a bell. It repeats every 20 seconds, at most six times. `page_bell` turns the sound off.
- Nothing is drawn during a game or a file transfer. There the notice waits for the next menu.
- The sysop presses `Y` in the main menu and takes the oldest page. If several are waiting, a list asks which one.

**In the panel:** If the control panel is open in the browser it counts as a sysop being present. A red banner with the caller's name appears bottom right, the sound repeats every 20 seconds (the browser only plays it after you have clicked into the page once) and the page title gets a telephone. “Answer” opens the chat window: you see the history and the line the caller is typing right now, and send your replies line by line with Enter. “End” closes the chat. Whoever answers first gets the page, in the terminal or in the panel. The panel view lags by about two seconds.

The caller waits at most `page_wait_minutes` (default 5) and can give up with `Esc` at any time. A page only works while a sysop is online, at most once a minute. `page_hours` restricts the times, e.g. `18:00-23:00`, also across midnight (`22:00-02:00`). Empty means always. Themes can ship their own header art `head_sysopchat`.

## Node messages

Main menu `N`: the BBS lists who can be reached. Pick the node number and write up to 70 characters. The recipient sees the line at the next menu, e.g. `*** Node 1, alice: Coming to the chat? ***`.

- At most one message every 10 seconds; a node accepts at most 5 unread notes.
- Someone who ignores you gets nothing, without you being told. Sysops always get through.
- Invisible sysops are listed for sysops only.
- The message is not stored. Use private mail for anything lasting.
- Own `menus.json` files need the item `node_msg`.
