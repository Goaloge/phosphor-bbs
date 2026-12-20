# FidoNet: running a hub

`"hub": true` turns the node into a hub for your own downlinks:

```json
{
  "hub": true, "max_hops": 20,
  "links": [
    {"name": "Uplink", "address": "2:240/1", "host": "hub.example.org", "password": "...", "areas": ["FSX_GEN"],
     "netmail": true, "default_route": true},
    {"name": "Downlink", "address": "2:240/10", "password": "...", "packet_password": "...", "areas": ["FSX_GEN"],
     "netmail": true, "route": ["2:250/*"], "areafix_password": "secret", "areafix_allow": ["FSX_*"]}
  ]
}
```

- **Echomail** is stored locally and passed to all other subscribers, respecting SEEN-BY and PATH.
- **Netmail routing:** exact link address, else longest matching `route`, else `default_route`. Only links with `"netmail": true`; never back to the sender; more than `max_hops` Via lines are dropped.
- **AreaFix:** netmail to `AreaFix`/`AreaMgr`, subject = `areafix_password`. Body: `+ECHO`, `-ECHO`, `%LIST`, `%QUERY`, `%HELP`. `%ALL` subscribes every allowed echo, `%-ALL` unsubscribes all. `%RESCAN ECHO 100` resends the last 100 messages of a subscribed echo (50 without a number, 500 per request at most). Only echoes matching `areafix_allow`. Subscriptions are stored in `data/ftn/subscriptions.json`.
- A link does not get a message that it sent or that already lists it in SEEN-BY or PATH. An echo must be in `areas` and the sender subscribed. Without `areafix_password` AreaFix is off for that link; an empty `areafix_allow` allows nothing. Subscriptions override the list in `ftn.json`.
- **Not included:** zone gating and forwarding echoes not stored locally; dates of forwarded messages are renewed, and netmail flags of passing messages are not kept. The nodelist has its own page, netmail flags are on the FidoNet page. Hub operation is tested only between Phosphor instances (leaf, hub, leaf over real BinkP).

## Echo groups

Instead of allowing every echo on its own, group them. The group is set on the echo, the permission on the link:

```json
"areas": {"FSX_GEN": {"area": "fsx_gen", "name": "General", "group": "GENERAL"}},
"links": [{"name": "Point", "address": "2:240/2", "areafix_password": "secret", "areafix_allow": ["@GENERAL", "FSX_BOT"]}]
```

- `@NAME` in `areafix_allow` allows all echoes of the group, including ones added later. Patterns like `FSX_*` still apply.
- The partner sends AreaFix `+@NAME` to order all allowed echoes of the group and `-@NAME` to drop them. Echoes added to the group later are **not** subscribed by themselves.
- `%LIST` shows the group after each echo, the reply to `+@NAME` names every changed echo.
- Case does not matter. In the panel the field "Gruppe" is on the board under Echomail.

## Running your own network (from 0.76.0)

Create the network under **Netzwerk → Netze und Uplinks** (a zone no known network uses, e.g. `99:1/1`) and its boards under Echomail. Then under **Netzwerk → Eigenes Netz**:

1. Tick "accept applications", enter your public host name, save.
2. Put the menu command **netjoin** on a menu item. Callers give the BBS name, location, host name and a note.
3. **Accept:** the BBS assigns the next free address and two passwords, adds the link with all echoes of the network, switches hub mode on and sends the info pack as private mail. Restart the BBS afterwards.
4. **Create nodelist:** the file is written to `data/netz/` and shown for copying. Distribution is up to you.

BinkP port 24554 must be reachable from the internet. Tested between Phosphor BBSes, not yet with other mailer software.
