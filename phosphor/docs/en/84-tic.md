# FidoNet: files by TIC and FREQ

In `config/ftn.json`:

```json
"tic":  {"enabled": true, "areas": {"NODELIST": {"area": "nodelist", "name": "Nodelists"}}},
"freq": {"enabled": true, "areas": ["utils"], "max_files": 10, "max_mb": 32, "daily": 50, "import_area": ""}
```
and per link `"tic_password"`, `"tic_areas"` (`"*"` = all), `"freq": true`, optional `"freq_password"`.
- **TIC in:** known link, right password, allowed area, size and CRC32 checked; duplicates and loops dropped; `Replaces` removes older versions (20 at most). A TIC waits up to 3 days for its file.
- **Hub:** passed on to subscribed links, never to the sender or to links in `Seenby`/`Path`; `Path`, `Seenby`, `Pw` and `To` are set per link. Only the sysop may upload to TIC areas. Bad files go to `data/ftn/bad`.
- **Answering FREQ:** a `.REQ` file is answered in the same session from `data/ftn/freq/` and `freq.areas`, with `*`, `?` and `NODELIST`, within the limits.
- **Requesting:** sysop menu `W` → `R`. Answers go to `data/ftn/freq_in/` or `import_area`; requests expire after 7 days.
- **Not included:** magic names other than `NODELIST`, FREQ replies on outgoing calls (only when answering). Tested only with self-made TICs and between two Phosphor instances.

## Ordering file areas at the hub (since 0.58.0)

File areas only appear when the first file of an area arrives by TIC, and for that you have to order the area at the hub. In the panel under **Netzwerk → Dateien (TIC)** (since 0.94.1; before that on the boards page), at the uplink under "FileFix at …":

1. **Request list.** The answer arrives as netmail for the sysop after the next call.
2. **Liste neu laden** (reload list): the hub's areas appear as a checklist (since 0.94.1, also for boards). Tick them and press **Angekreuzte bestellen** (order ticked). Anything missing from the list goes into the **Von Hand** (by hand) field, separated by spaces, then press **Order**. **Cancel** gives an area back.
3. After the next call the hub sends the files. With "create file areas automatically" the BBS makes every new area itself, in the network's folder and in alphabetical order.

Requirements: "Netmail via this link" is on and the uplink has its AreaFix password, which also serves FileFix.

## Auto-hatch: distributing your own files

With `"hatch": true` on the TIC area (or the checkbox in the panel under Dateien & FREQ) every **new** file of that area goes to the net by itself:

```json
"tic": {"enabled": true, "areas": {"UTIL": {"area": "util", "name": "Utilities", "hatch": true}}}
```

- Recipients are all links with a `tic_password` whose `tic_areas` contain the area (or `"*"`).
- What is in the area when you switch it on is **not** sent. Unticking and ticking again starts over.
- Only approved files are sent, no pending uploads. Files received by TIC count as known.
- Checked about every 30 seconds and before each call. The file description becomes `Desc`/`LDesc`.
- Names with spaces or special characters cannot go by TIC; they are logged as a warning.
- The state is kept in `data/ftn/hatched.json`.
- Caution: if someone uploads into the area and you approve the file, it goes to the net. Set the upload right accordingly.
