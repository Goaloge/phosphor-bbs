# FidoNet: nodelist

Put an FTS-5000 list in `data/ftn/nodelist/` (text or ZIP, e.g. `nodelist.003`). The newest file matching `"nodelist"` is used and checked every 30 seconds.
- **Search:** message menu `L` by address (`2:240/*`), name, sysop or place.
- **Netmail check:** shows the target; warns for down, hold or unknown nodes. `"nodelist_strict": true` forbids unknown ones.
- **Connection data:** a link without `host` and with `"use_nodelist": true` takes `IBN`/`INA` flags.
- **Routing (hub):** without a direct link or `route`, netmail goes to the link that is the target's hub or host in the nodelist, then to the default route. Point addresses count as their boss node.
- **Incoming:** `"nodelist_accept_inbound": true` accepts `NODELIST.nnn/Znn/ZIP` only with a correct header CRC; the last four are kept.
- **Via TIC (since 0.90.4):** with the same setting on, a nodelist or nodediff that arrives as a file in a TIC area (such as `NODELIST.Z52` in area `NODELIST`) is taken over too. The file also stays in the file area for download.
- **Nodediffs:** applied automatically by BinkP or with `python3 -m phosphor nodediff NODEDIFF.010`, only if the CRC in the header of the **new** list is correct, so a wrong base list, transfer errors or tampering change nothing. The diff must cover the whole base list (commands `C`, `D`, `A`); the last four lists are kept.
- **Not included:** point lists, ARC/ARJ, FREQ fetching. Tested against self-made files only: check the CRC status first.

**Several networks:** every network has its own nodelist folder. The browser for callers searches all of them together; if an address is in two lists, the main list wins. Netmail is still checked against the list of its own network. Cleanup works per list (the last four).
