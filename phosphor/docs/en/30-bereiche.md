# Message areas, folders and lists

## Reading, replying, forwarding

Below each message:

- `R` replies publicly on the board.
- `M` replies privately to the author's mailbox. This only works for local messages; for FidoNet and other networks use netmail.
- `F` forwards a copy to another board you may post in. The copy names author, board and date and counts towards the message limit. If the target board is networked, it goes out too.

## Setting read pointers

`Z` in the message menu. The BBS remembers per board how far you have read.

- `A` marks everything read.
- `D` asks for a date (YYYY-MM-DD); everything from that day counts as new again.
- Then choose one board, or press Enter for all.

Pointers follow the order of messages on the board, so older messages that arrived from a network after the first match show up too.

## Folders for message and file areas

Both bases are trees: **folders** contain subfolders (any depth) and areas.

- **Callers** see a numbered list: folders first (`[+] Name` with totals and new entries), then areas. A number opens a folder or reads an area, the path is shown above, **Enter** goes up one level.
- **In the control panel:** folders can be collapsed and expanded with the arrow before the name (also “Collapse all / Expand all”); the state is remembered. The search box finds areas by name, tag and description and shows only hits with their folders. A **right click** on an area opens a menu (edit, copy, delete), on a folder (edit, new area inside, collapse/expand). **Copy** (also the ⧉ button) opens the dialog for a new area with all settings of the original; only the tag (and for file areas the disk folder) are empty.
- **Order:** subfolders first, then areas, in the configured order. New entries go to the end.
- **Folder rights:** level, groups and access expression apply to **everything below**. An area is visible only if it and all folders above it allow it, including search, newscan, QWK and NNTP. Sysops see everything.
- Normal users only see folders that contain something visible to them.
- Folders exist separately for messages and files; existing areas stay on the top level after an update. Only empty folders can be deleted.
- Folders can also be managed in the BBS sysop menu (`S` → `M` messages, `F` files): number opens, `O` new folder, `N` new area, `E` edit folder, `U1`/`D1` reorder, `M1` move, Enter up.

## Framed lists and lightbar lists

Names, descriptions and subjects that are too long are shortened in the list (`»`, file names in the middle). On the selected row they scroll as a marquee after about one and a half seconds; other rows and the number columns stay put (since 1.0.52).

With ANSI, board, message and file lists sit in a frame with a scroll bar (from 40 × 14 and in lightbar mode). Up/Down, Home/End and number + Enter move the bar; Right/Left and PgDn/PgUp scroll page by page (since 1.0.53). Enter opens, `Q` or Esc goes back. Header art: `screens/head_messages.ans` and `head_files.ans`. Frame colours are the theme texts `list.frame` and `list.title`.

- **Move:** arrows, page keys, Home/End; number plus Enter jumps and opens. The footer shows the position.
- **Opening a board = subject list:** with the lightbar a board first shows the list of all messages with number, subject, sender and date (`*` = unread). The bar stands on the first unread message. Enter opens it, Q while reading leads back to the list, Q in the list back to the boards. Without the lightbar (hotkeys, line mode, no ANSI) you read the first unread message right away as before; `L` shows the list there too.
- **Open and back:** Enter or right arrow opens; Q, Esc or left arrow goes back.
- **File lists:** space marks files; `D`, `A`, `Z`, `V` apply to the marked files, otherwise the line under the bar. Sysops: `K` delete, `E` edit, `M` move.

Without ANSI, in line mode, hotkeys-only mode or windows below 8 lines you get the classic numbered lists.

The file list shows who uploaded each file; the detail view (Enter) lists it as "Uploaded by".

## Separator lines and arranging (since 0.69.0)
The lists of message and file areas can be split into groups with a **separator line**, for example `[FIDO-Net] Germany`.

In the control panel under **Bereiche** (areas) press **Anordnen und Trennzeilen …** (arrange and separators; the panel is German):
- Drag rows with the mouse or move them with ▲ ▼, also into another folder, whose access rules then apply.
- **+ Trennzeile** adds a separator at the top; type its text and drag it into place. It covers everything below up to the next one.
- **A–Z** sorts the areas between separators by name.
- **Ordner der obersten Ebene** (top-level folders, the first box) are sorted the same way, with separators and A–Z. Folders and areas cannot be mixed.
- **Speichern** saves everything at once.

A separator is shown to everyone who may see at least one area below it. New areas (also those created from the networks) go to the end. A separator stays with the area below it: moving that area with ▲ ▼ in the normal list takes it along.

## Look of the area list (since 0.69.1)
Under **Texte** (texts, per theme and language) you can adapt the list. Colour codes are `|00` to `|15`.

| Key | For | Placeholders |
|---|---|---|
| `list.heading` | separator line | `{title}` text, `{line}` fills the remaining width |
| `list.heading.char` | character of the line, e.g. `─`, `═` or `-` | |
| `list.row.area` / `list.row.folder` | row of an area / folder | `{nr}`, `{name}`, `{total}`, `{newcolor}`, `{new}`, `{desc}` |
| `list.new` / `list.zero` | colour of the “new” number with / without new items | |
| `list.frame`, `list.title` | frame and title | |
| `msg.areas.header`, `files.areas.header` | column header | |

Placeholders have fixed widths so the columns line up. If you change their order, adapt the column header. The selection bar keeps its own colour (`bar.color` or the caller's choice).

## Subscribing to boards

In the board list (message menu → `A`) a `*` precedes every board you have subscribed to. Only subscribed boards count for the message at login, the search for new messages and the quick scan. The message names the new posts in subscribed boards (with the number of boards) and the new private mail separately.

| Key | Effect |
|---|---|
| `S` | subscribe to / unsubscribe from the board under the bar; on a folder all boards in it |
| `F` | show only subscribed boards, again: all |
| `/` | search a word in name, tag and description (empty = off) |
| `A` / `N` | subscribe to / unsubscribe from all visible boards (with a question) |

Without the light bar: `s3` toggles board 3, `f`, `a`, `n` and `/word` act like the keys. Which network boards new users and newly created network boards get is set by “Network boards subscribed from the start” (`echo_subscribed`, default: off). Existing users keep their choice. Local boards without a network are always subscribed until someone unsubscribes. The former selection under key `B` of the message menu is gone; custom menus with the action `msg_scan_areas` keep working.

## Announcing new files

The BBS can regularly post a message listing the newest files to boards of your choice. Net boards send it to the network with the next poll, like any local message.

Settings (backend, also in `bbs.json`):

- `filenews_days`: interval in days, `0` = off (default).
- `filenews_boards`: the boards. In the backend you tick them in a searchable list; `bbs.json` holds tags or echo names.
- `filenews_areas`: only these file areas (tags). Empty = all.
- `filenews_lang`: language of the message.

Only approved files a **new user** may see are listed, at most 100, grouped by area. If there is nothing new, nothing is posted. After switching it on the first message goes out right away and covers the last `filenews_days` days. You can also trigger it with the event "Announce new files". The sender is the sysop account; nets that require real names need one. Check the rules of a foreign net board before posting there, many do not allow advertising.

## Posting an advertisement to boards

Settings → Basics → **Advertisement** (Einstellungen → Grundlagen → Werbetext): interval in days (`ad_days`, `0` = off), boards (`ad_boards`), subject and text (`ad_text`, up to 4000 characters). `{bbs}` and `{sysop}` are replaced. Restart the BBS after saving; the first message then goes out right away. You can also trigger it with the event “Werbetext verteilen”. The sender is the sysop account. Only post ads to boards that allow them (usually named `…ADS` or `…BBSADS`).

**With an ANSI picture:** pick one under “Bild zum Werbetext” (`ad_art`), either from the instance’s `gallery/` folder or the bundled `advert.ans`, and tick the boards that should receive it under “Bretter für den Werbetext mit Bild” (`ad_art_boards`). All other boards get the text only; if a board is in both lists, the picture wins. A line `[ANSI]` in the text sets the place, otherwise the picture comes first. `{bbs}` and `{sysop}` are replaced in the picture too. Many network boards do not want colour codes, so check their rules first. “+ Bild hochladen” below the list puts a file from your computer into the gallery, where callers can see it too.

## Reply threads

Below the subject you see whether a message is a reply or has replies. `O` reads the original, `E` the first reply, `X` the next reply to the same original.

The line above the commands is the text `msg.rule` (backend → Texts): choose characters and colour freely; a single space hides it.
