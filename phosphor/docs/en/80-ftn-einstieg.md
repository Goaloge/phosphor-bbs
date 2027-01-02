# FidoNet: your first connection

## The terms
- **Network:** a group of boards exchanging messages.
- **Uplink:** the board you get your mail from.
- **Echo:** a public board in the network.
- **Netmail:** private network mail.
- **Address:** `zone:net/node`, e.g. `2:240/9999`.

## Preparation
1. Ask the network coordinator for a node number.
2. Your uplink gives you: address, host name and port, session password, packet password, AreaFix password.

## Enter it
1. Panel → Netzwerk → Netze und Uplinks: your address, origin text.
2. Add the link: address, host, passwords, netmail on.
3. Polling interval, e.g. 60 minutes.
4. If you already know the names, type them into "Von Hand" (by hand) and press **Bestellen** (order), without creating a board first (since 1.0.25).

## Naming networks and switching them on or off

Every card under **Netzwerk → Netze und Uplinks** has the switch “Network enabled” and the field “Name of the network”. The card, the folder in the message tree and the line in the “Network addresses” box of the message menu are called what you enter (see “More networks”). Restart the BBS after saving.

## Order boards
1. Netzwerk → Bretter (Echomail): "Liste anfordern" puts a netmail to AreaFix into the outbound.
2. After the next call the answer is in your mail.
3. Start with **one test echo** and map each echo to a local area. New areas go into the folder of the net at the next start; where you move them afterwards, they stay.

The hub’s list has three groups: **Not ordered**, **Ordered** (requested by you, nothing received yet) and **✓ Set up**.

## First call
In the panel: **Netzwerk → Netze und Uplinks**, at the uplink **"Jetzt abrufen"** (also next to "Liste anfordern" under **Echomail**). The call is made by the running BBS, so it must be running, and the link must be saved and the BBS restarted afterwards. Next to the button you see when it last called and what came out (for example `ok: sent 0, received 3` or the reason for the failure); this also covers the automatic calls at the "Abrufen alle … Minuten" interval.

Or in the sysop menu `W` with `P`: poll and check for errors; `bbs.log` has details. Then write a test message in the test echo.

## If nothing arrives
| Symptom | Cause |
|---|---|
| no connection | host, port, firewall |
| password rejected | session password |
| packets in `data/ftn/bad` | wrong packet password, unknown sender or broken packet |
| "Zurückgehaltene Post" notice on the Echomail page | The hub sends echoes you have no board for yet. The mail waits in `data/ftn/held` (see below) |
| files in `data/ftn/other` | `.tic` files and nodelists the hub sends along while TIC is off on your side |

## Also possible
- **Encrypted connection** (BinkP over TLS): page on several networks.
- **Distributing your own files** (auto-hatch): page on TIC and FREQ.
- **Allowing echoes by group:** page on hub operation.
- **Urgent or held netmail:** netmail flags on the FidoNet page.

## Important
FidoNet functions are tested only between Phosphor instances, not against binkd, Mystic or Synchronet. Tell your uplink and start carefully.

### Creating boards automatically

If you want to read all echoes of a hub, as in Mystic, switch on "Create boards for new echoes automatically" under **Network → Networks and uplinks → More settings**. From then on the BBS creates a board for every new echo that comes from one of your uplinks and subscribes it at the uplink. This also covers mail that is already waiting ("Held mail"): if you switch the option on later, the waiting echoes get their board on the next run and the messages are filed. The daily limit and the patterns apply as well.

| Setting | Meaning |
|---|---|
| Only create these echoes automatically | Patterns with `*` and `?`, separated by spaces, for example `*.GER FSX_*`. Empty = all |
| Maximum new boards per day | Safeguard against a flood, default 500 |

Boards are named like the echo (short code in lower case, at most 20 characters). Messages that were discarded before you switched it on do not come back; ask the uplink for `%RESCAN` via AreaFix for that. If you do not want an echo after all, delete the board on the Echomail page and unsubscribe it at the uplink.

To get started: **"Look back 2 days"** (or 7) at the uplink makes the BBS ask for the last days of all subscribed echoes again via AreaFix `%RESCAN D=n`. The answer arrives with the next call, and thanks to the switch all boards are created at once, with their messages.

## Creating file areas automatically (TIC)

As for boards, each network has the switch **"Create file areas for new TIC areas automatically"** (under "More settings"). Requirements: TIC is switched on under "Files & FREQ", and the uplink has a **TIC password**. If a `.TIC` then arrives for an area you have not entered, the BBS creates the file area (short code from the area name, at most 20 characters) and subscribes it at the uplink. The same patterns and the same daily limit as for boards apply. A wrong TIC password never creates an area. The list is kept in `data/ftn/auto_areas.json`.

With **"Put new boards and file areas into a folder named after the network"** (default: on), all automatically created boards and file areas appear grouped under one folder, for example "Fidonet", in the message and file menus.

**Commands to the hub (since 1.0.38):** under **Echomail** and **Files (TIC, FREQ)** pick per uplink what goes to AreaFix or FileFix: lists (`%LIST`, `%LINKED`, `%UNLINKED`), order or drop everything (`%ALL`, `%-ALL`, with confirmation), help (`%HELP`); for message areas a rescan (`%RESCAN D=n`, Mystic syntax), for files `%RESEND <name>`, `%PAUSE`, `%RESUME` (htick). The reply arrives as netmail; not every hub knows every command.

**Descriptions (since 0.59.0):** The BBS fills in the description of a board or file area itself as soon as the hub knows it. For file areas it is the `Areadesc` field in the TIC file. For boards and file areas the BBS reads it from the answer to "Request list" (AreaFix and FileFix, lines like `RTN_ADM   RetroNet administration`). As long as nothing is known, "FidoNet echo …" stands there. A description you wrote yourself always stays. Since 0.83.0 the BBS asks for this list itself when it creates a board or file area without a description (and at startup for existing ones with the default line): one netmail `%LIST` to the hub, at most once a week per link. The link needs “netmail over this link” and the AreaFix password. The request goes out with the next poll, the reply arrives with a later one. Lists from hpt/htick hubs are read too; areas they mark with `*` count as ordered in the picker (since 1.0.37). If a reply holds both the message and the file area list (BBBS hubs), they are read separately (since 1.0.34). Status replies such as "TAG ....... already linked" are not taken as a description (since 1.0.56).

The overview shows under “Network polls” the last call per uplink and a countdown to the next one (since 1.0.30). The call itself may start up to 30 seconds after zero.

Older files cannot be requested retroactively: FileFix in Mystic and htick has no `%RESCAN` (the button added in 1.0.31 was removed in 1.0.36). Fetch single files with a file request (FREQ).

Every AreaFix/FileFix reply lands in the mailbox, and a new full list replaces the old one (since 1.0.33).
