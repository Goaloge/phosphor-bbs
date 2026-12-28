# FidoNet: basics

By default the BBS is a **leaf node**: it exchanges echomail and netmail with uplinks and forwards nothing. Enable it with `config/ftn.json`:

```json
{
  "enabled": true,
  "address": "2:240/9999",
  "origin": "My Box",
  "binkp_port": 24554,
  "links": [
    {"name": "Hub", "address": "2:240/1", "host": "hub.example.org", "port": 24554,
     "password": "sessionpassword", "packet_password": "packetpw", "areas": ["FSX_GEN"],
     "poll_minutes": 60, "netmail": true}
  ],
  "areas": {"FSX_GEN": {"area": "fsx_gen", "name": "FSX General"}}
}
```

- `areas` maps an echo tag to a local message area (created at start). A link only receives the echoes in its own list.
- **Tosser:** packets (type 2+) and ZIP bundles in `data/ftn/inbound`, only from known links with the right packet password; duplicates, loops and unknown echoes are dropped, broken files go to `data/ftn/bad`. Netmail to us lands in private mail (unknown recipient: sysop).
- **Scanner:** new posts in linked areas and netmail become packets in `data/ftn/outbound/<link>/` with MSGID, REPLY, CHRS, SEEN-BY, PATH, tearline and origin.
- **BinkP:** links with `host` are polled every `poll_minutes`, calls are accepted on `binkp_port` (CRAM-MD5 or plain). Interrupted receives are resumed (see below); no compression, no encryption without TLS.
- Sysop menu `W` shows links and queue, polls, tosses and scans.
- **Important:** tested between Phosphor instances only, **not** with binkd, Mystic, Synchronet or a real network. Talk to the coordinator first and start with a test echo. Passwords are stored in clear text in `ftn.json`.

## Netmail flags

When writing netmail the sysop (level 200+) is asked how to deliver it:

| Key | Meaning |
|---|---|
| Enter | normal: goes with the next mail exchange |
| `C` | **Crash:** packed at once and the responsible link is called right away |
| `H` | **Hold:** not delivered by us; it waits until the partner calls |
| `D` | **Direct:** only to the link that is the destination itself, no routing |

- Crash and Hold also set the flag in the message. Without a host on the link no call is possible.
- If `D` has no link of its own the BBS says so and sends the normal way. A foreign address is never dialled.
- Held packets are in `data/ftn/outbound/<link>/hold/`.
- Other users are not asked; their netmail is always normal.

## Importing echo lists

Networks ship their echoes as `FIDONET.NA` (messages) and `FILEBONE.NA` (files). To add them to `config/ftn.json`:

```
python3 -m phosphor import-echos FIDONET.NA --dir instance --link Uplink --dry-run
```

- `--dry-run` only shows what would be added. Leave it out to save; the old file is kept as `ftn.json.vor-import`.
- `--files` reads a `FILEBONE.NA`, `--group NAME` sets the echo group.
- `--link` assigns the new areas to a link. This orders nothing: write to your uplink’s AreaFix yourself.
- Existing echoes stay unchanged. **Every new entry becomes a board on restart.** Trim the list to what you want first.

## Interrupted transfers

BinkP resumes: a partly received file stays in `inbound/.partial/` for up to 7 days and is requested from that point next time (`M_GET`).

## Netmail in the mailbox

Netmail to a user of your BBS lands in their private mailbox (main menu `[E]`). It is marked with **`@`** before the sender, who appears as "Name (address)". Press **`[R]`** to reply: name and address are filled in automatically, the subject becomes "Re: …", and the reply goes out as netmail with the next call. Netmail to a name that does not exist on your BBS goes to the sysop with "[for Name]" in the subject.

## Real name instead of handle (since 0.63.0)
Some networks only allow real names. Tick “Nur mit echtem Namen schreiben” for the network under **Netze und Uplinks** (in `ftn.json`: `"real_names": true`) and restart the BBS. Posts on that network's boards and netmail into it then carry the **real name** from the profile. If it is missing, the BBS asks for it (first and last name) and saves it. Posts over NNTP and QWK without a real name are refused. Incoming netmail to the real name is delivered. Everywhere else the handle stays.

## PING, time zone, returns (since 0.64.0)
- **PING:** netmail to the name “PING” at your address is answered with “Pong” and the path it took.
- **Time zone:** outgoing echomail and netmail carry `TZUTC`.
- **Notice:** before writing netmail the BBS says that it can be read on the way.
- **As a hub:** routed netmail without a route (or in a loop) is returned to the sender with the reason.
- The BBS does not observe the **Zone Mail Hour** by itself.

## ANSI art in network areas

Many echoes carry pictures as ANSI graphics. On import Phosphor keeps only the colour and cursor commands and computes the finished picture from them when you read it (80 columns). No other control sequence reaches the terminal. Without an ANSI terminal, when quoting, and over NNTP and POP3 the picture appears as text without colours. Messages imported up to version 1.0.11 are restored on display.
