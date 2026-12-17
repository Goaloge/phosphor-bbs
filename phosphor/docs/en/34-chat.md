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
`/page` only reaches sysops who are online, at most every 2 minutes. `page_hours` restricts the times, e.g. `18:00-23:00`, also across midnight (`22:00-02:00`). Empty means always.

## Node messages

Main menu `N`: the BBS lists who can be reached. Pick the node number and write up to 70 characters. The recipient sees the line at the next menu, e.g. `*** Node 1, alice: Coming to the chat? ***`.

- At most one message every 10 seconds; a node accepts at most 5 unread notes.
- Someone who ignores you gets nothing, without you being told. Sysops always get through.
- Invisible sysops are listed for sysops only.
- The message is not stored. Use private mail for anything lasting.
- Own `menus.json` files need the item `node_msg`.
