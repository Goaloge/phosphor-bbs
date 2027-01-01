# FidoNet: several networks

## In the control panel

Netzwerk → Netze und Uplinks (addresses, links, routing, hub, nodelist, further networks), Echomail (boards, AreaFix orders), Files & FREQ. `"uplink_password"` is your AreaFix password at that uplink; `"active": false` pauses a link.

## Several networks

The top level of `ftn.json` is the main network; more go under `networks`:

```json
{
  "enabled": true, "address": "2:240/9999", "binkp_port": 24554,
  "links": [ ], "areas": { },
  "networks": [
    { "name": "fsxnet", "address": "21:1/100",
      "links": [ { "name": "fsx uplink", "address": "21:1/1", "host": "...", "password": "...", "areas": ["FSX_GEN"], "netmail": true } ],
      "areas": { "FSX_GEN": { "area": "fsx_gen", "name": "fsxNet General" } } }
  ]
}
```

Each network needs its **own zone** and unique echo and TIC names. One BinkP port serves all (in the interface under “For all networks”). **Name (since 1.0.38):** every network card in the interface, the first one too, has a “Name of the network” field (`title`); the card and the folder in the message and file tree are called that. **Switching on and off (since 1.0.38):** every network has its own switch (“Network enabled”, `"enabled"` per network). A disabled network does not call, accept or send; posts and netmail wait until it is enabled again. If an additional network has no entry, the top-level value applies. Restart the BBS after changing it. **Domain (since 0.42.0):** some uplinks expect the address with a domain, for example `21:1/100@fsxnet`. Set it per network (panel: Netzwerk → Netze und Uplinks, field "Domain", or `"domain"` in `ftn.json`): lower-case letters, digits, `_`, `.` and `-`. Empty means no domain, as before. It is not inherited from the main network. Addresses the other side sends with a domain were accepted before. **Order (since 0.57.1):** boards and file areas in the network folder are alphabetical; new ones slot in themselves as long as you have not rearranged them by hand. **Display name (since 0.57.0):** `"title": "RetroNet"` in the network entry (panel: field "Display name"). This is what the folder in the message and file tree is called, with capitals (up to 40 characters); empty means the short name. If you add or change it later, the existing folder with all its boards is renamed. Folders: `data/ftn/nets/<name>/`.

## Encrypted: BinkP over TLS

Without TLS mail and files cross the line readable. When both ends are set up for it, BinkP runs encrypted.

**Being called:** create a certificate (`python3 -m phosphor cert`), set `"binkp_tls_port": 24553` in `ftn.json` (or "BinkP-TLS-Port" in the panel) and restart. The normal `binkp_port` stays. The fingerprint is logged at start; give it to your partner by another channel.

**Calling:** set `"tls": true` on the link, the partner's TLS port as `port` and, for a self-made certificate, `"tls_fingerprint": "…"`. Without a fingerprint only a certificate of a recognised authority is accepted. If the check fails nothing is sent, not even the password.

**Notes:** this is TLS from the start on its own port, not an upgrade inside the session. There is no generally fixed port, agree on one. Tested Phosphor to Phosphor, not with other mailers. A new certificate changes the fingerprint.


## Network addresses in the message menu (since 1.0.39)

The message menu shows one line per enabled network with your name and the address of the BBS, for example `fsxNet  Name@21:4/120`. Networks that require real names show your real name; long entries get their own line. Network names come from the network cards in the interface. In a menu with an ANSI picture the box sits at the bottom of the picture; if it does not fit between the items and the input line it is left out. `"netbox": false` on the `messages` menu in `menus.json` turns it off.

**Designing and switching off (since 1.0.40):** the box is the theme picture `netbox`, edited in the ANSI editor under “Nachrichten und Post” (per language `netbox.de` and `netbox.en`). The line holding `|XN` (network) and `|XA` (name@address) is repeated for your networks; two `|XN` in that line give two columns. A field is as wide as the placeholder plus the spaces after it. Real names are never abbreviated: an entry that does not fit gets its own line. Turn it off for everyone under Settings (`netbox_show`); every caller can hide it under “Edit profile”.

**One hub, several networks:** if a hub delivers TIC files of several networks in one session, the BBS sorts them into the right network by the sender's address. Each network needs its link with a TIC password.

**Nodelists of small networks:** when a file such as `CNET.z01` or `FSXNET.Z01` arrives by TIC, the BBS checks its content (header line, checksum, own zone) and imports it into the nodelist browser. The network's option to accept inbound nodelists must be on.
