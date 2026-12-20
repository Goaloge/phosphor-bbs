# Troubleshooting

## The BBS does not start
- Is another one already on the port? Change `port` or stop the other.
- Does it report a broken file (`bbs.json`, `ftn.json`)? The panel shows the log; the previous version is next to it as `.bak`.

## Nobody can connect from outside
`host` must be the right interface and the port open in router and firewall. Test with `localhost` first.

## Umlauts or frames look wrong
Wrong character set. Turn off `detect_terminal` and choose by hand: SyncTERM and NetRunner usually CP437, modern terminals UTF-8.

## Login waits a second
The terminal does not answer the detection query. Harmless.

## A new menu item is missing
You have your own `menus.json` in the instance theme. Add the action (see the menu reference) and check with `python3 -m phosphor menucheck`.

## Zmodem does not work
`sz` and `rz` (lrzsz) must be installed. Otherwise use Ymodem.

## A door does not start
Look at the log. DOS doors: check the DOSBox-X path, start command and FOSSIL driver, enable "show window".

## I locked myself out
`python3 -m phosphor passwd <sysop>`. For an IP ban add the address to `config/ip_whitelist.txt`.

## Changed settings have no effect
`bbs.json` is read at startup: restart the BBS. Texts, menus and art are reloaded automatically.

## Optional packages
| Sign | Read on |
|---|---|
| ZModem or SSH missing | page "Optional packages: SSH and ZModem" |

## Setting logs and time limits (since 0.41.0)

- **Logs** (`bbs.log`, `audit.log`): `log_level` (`warning`, `info` or `debug`), `log_max_kb` (size per file, default 1000) and `log_keep` (how many old files, default 5). They are under Settings → "Sicherung & Wartung" and apply after a restart. With `warning` only important things remain, with `debug` there is much more (for troubleshooting). On a Raspberry Pi with a small SD card prefer few and small files.
- **BinkP times** (network mail): `binkp_timeout` (seconds without data until abort, default 60, 10 to 600) and `binkp_session_minutes` (longest session, default 15). If you have slow links, raise the first. They are under "Zugänge".
- **BBS location** (`bbs_location`): themes can show it with `|BL`.
- **Reachability:** on the overview, the card "Erreichbar unter" shows for each configured port whether it answers on this computer right now (✓ or ✗). It only connects briefly and sends nothing. This says nothing about reachability from the internet; for that see "Putting the BBS online".

## The poll log (since 0.44.0)

Every FidoNet call is written to `data/logs/fidopoll.log` in a format like Mystic's: one line per step, with month, day and time in front.

```
Dec 18 18:10:03 ---
Dec 18 18:10:03 Scanning 75:49/0
Dec 18 18:10:03 Queued 1 files (784 bytes) to 75:49/0
Dec 18 18:10:03 Polling BINKP node 75:49/0 (Blackice BBS)
Dec 18 18:10:03 Connecting to blackice.bbsindex.de port 24554
Dec 18 18:10:04 Connected IPV4 to 62.143.239.68
Dec 18 18:10:05 System BlackIce
Dec 18 18:10:05 Mailer Mystic/1.12A43 binkp/1.0
Dec 18 18:10:05 Sending: 00000089.su0 (784 bytes)
Dec 18 18:10:06 Session ended (1 sent, 1 rcvd, 0 skip)
```

- **Where to look:** in the panel, the **"Protokoll"** button at every uplink (Netzwerk → Netze und Uplinks and Echomail). It shows the **last call to that link** and refreshes while a call is running. The whole file is under **System → Protokoll** ("FidoNet-Anrufe"). There (since 0.82.0) you can filter by text, pick the line count (200–5000), open an older rotated file and pause the view.
- **What is in it:** connection to host and port, the remote's details (System, SysOp, Location, Mailer, Info …), every file with its size, the end of the session with sent, received and skipped, and on errors the reason (`Unable to connect: …`, `Session failed: …`). No host entered? Then it says `No host configured for …`.
- **Calls to you:** when a hub calls you, you see `Incoming BINKP from <address>`, `Remote is …` and the session end.
- **Size:** like the other logs the file rolls over at `log_max_kb` and keeps `log_keep` files.
- **Safety:** the remote's details are stripped of control characters and shortened before they reach the file. They cannot smuggle in lines of their own.

**"Jetzt abrufen" button:** if the host, port, TLS or password changed since the BBS started, the BBS does not call with the old setting but reports "saved, but the running BBS still uses the old setting … Restart the BBS".

## Mail for echoes without a board (since 0.45.0)

If the hub sends you messages for an echo that has no board on your side (or whose uplink is not entered), **Phosphor no longer throws them away** but keeps the packet in `data/ftn/held`.

- **See it:** on **Netzwerk → Bretter (Echomail)** a notice at the top reads "Zurückgehaltene Post: N Nachrichten" with the echo tags and their counts. The poll log says `Held N message(s) for echoes without a local board: …`.
- **Sort it in:** create a board for the echo ("+ Brett"), tick the uplink there, save and restart the BBS. On the next pass the waiting mail is sorted in; messages that already exist are not created twice.
- **Cleaning up:** held mail is deleted after 30 days and limited to 5000 packets and 256 MB. At the limit a warning appears in the operating log and new packets are discarded as before.
- **Important:** this only covers mail that arrives from 0.45.0 on. What an earlier call already discarded is gone.

## Files that are not mail (since 0.45.0)

`.tic` control files, nodelists (for example `BBSNnode.011`) and other files the hub sends along that are not message packets now go to `data/ftn/other` instead of ending up as "unusable" in `bad`. That is not an error. They are deleted after 30 days. To process them, switch on TIC under **Netzwerk → Dateien (TIC, FREQ)**. A refused file request (`.req`) still stays in `bad`.

## Call aborts: "unexpected data frame" (fixed in 0.45.1)

When the hub had a large backlog, the call aborted with `Session failed: unexpected data frame` as soon as it offered a file that was too large. Phosphor refuses such files with M_SKIP, but the hub had already started sending the first data blocks, and those counted as an error. Now they are ignored, the poll log says `Skipping <file> (… bytes): <reason>` (too large or not enough free space), and the call carries on. The refused file stays at the hub. Since 0.46.0 the limit is 1 GB (before: 32 MB), see below.

- **Several networks on the same hub** now call **one after the other**, not at the same time. While one waits the log says `Waiting: another call to <hub> port <n> is still running`.
- **When a call aborts,** the poll log also has `Last frames: …`: the last frames with direction (`<` from the hub, `>` from you), kind, file name and size, **never passwords**. It shows what the hub sent last. Send me that line when a call aborts.

## Backlog at the hub: large bundles (since 0.46.0)

On the first connection a hub often has days of mail collected for you, as **weekday bundles** (`….mo0` to `….su0`, ZIP) of tens or hundreds of MB. Phosphor now fetches them and processes them **packet by packet** without stopping the BBS: telnet sessions keep running. Limits: 1 GB per file, 2 GB per call, at least 512 MB stay free on the disk.

- **What happens to mail for echoes without a board** you set per network: **Netzwerk → Netze und Uplinks → "Post für Echos ohne Brett"**.
  - **Automatic** (default): normal mail is kept, mail from large bundles (from 32 MB) is discarded. A backlog almost only consists of echoes you never ordered and would fill the store otherwise.
  - **Always keep:** everything waits in `data/ftn/held` (30 days, 5000 packets, 256 MB; when full the rest is discarded).
  - **Always discard:** only mail for existing boards stays.
- **What was discarded** shows on **Netzwerk → Bretter (Echomail)** ("Verworfene Post" with the most frequent echoes) and as `Dropped …` in the poll log. If you want to read one of them, create a board and order it via AreaFix.
- **Packets with very many messages** are allowed (up to 50,000 per packet, before: 2,000). Very strongly packed entries (ratio over 400:1 above 1 MB) count as a zip bomb and go to `bad`.
- **Duration:** about 30,000 messages per second on a Mac, noticeably fewer on a Raspberry Pi. A bundle of several hundred MB can take minutes.

### Single broken packets inside a bundle

A bundle (`.mo0`, `.tu0` …) often holds thousands of packets. If one of them is broken, **only that one** is skipped and counted; all the others are processed and the bundle is deleted afterwards. The operating log says "kaputte Pakete übersprungen", and up to three samples are kept in `data/ftn/nets/<net>/bad` for inspection. Errors that apply to the whole file (wrong packet password, unknown sender) still send the whole bundle to `bad`.

## How large do the logs get?
`bbs.log`, `audit.log` and `fidopoll.log` never grow without limit: at `log_max_kb` (default 1000 KB) a new file starts and at most `log_keep` old ones (default 5) are kept, about 6 MB per log with the defaults. `run.out` (console output when the control panel starts the BBS) is emptied at each start and, since 0.68.2, also at `log_max_kb`. As a Linux service the BBS also writes to the system journal, whose size the system limits. Logs of third-party programs in door folders are not managed by the BBS.
