# Bundled games: Radio Silence and Traceless

Phosphor BBS ships two multiplayer doors. Both are plain Python programs (3.9+, no extra packages), draw ANSI screens
at 80×24, speak German and English according to the caller's language and allow several nodes at once: every action
is one database transaction.

## Installed automatically

Setting up (`python -m phosphor init`) copies both games to `doors/funkstille/` and `doors/spurlos/` of the instance
and adds them to `config/doors.json`: **[F] Funkstille / Radio Silence** and **[S] Spurlos**, minimum level 10.
Running `init` on an existing instance adds them later and refreshes the files; save games and your own changes to
the entry (key, level, name) are kept. If a key is already taken the game is skipped with a note; pick another key
with the script in the game folder:

```
python3 phosphor/games/spurlos/install.py <instance> --key X --level 20
python3 phosphor/games/spurlos/install.py <instance> --uninstall
```

`--uninstall` only removes the entry; the save game stays in `doors/<game>/data/` and is backed up with `doors/`.
On Windows use `py` instead of `python3`. The entry holds the full path; after moving the instance run `init` or the
script once more (otherwise the BBS looks for the folder under `doors/`, see “DOS doors”).

## Radio Silence (Funkstille)

The world has gone quiet. As a radio operator you scan frequencies, drive a rover over a 16×8 map, decode messages,
drown out static ghosts, build a relay net and find Hedda's logbook until the net reaches ZERO POINT.

- **Alone:** loot ruins and towns, five kinds of messages, workshop, ranks, a daily task, twelve logbook pages and a
  finale.
- **Together:** one relay net for everybody (anyone can extend foreign masts), destroy jammers together (loot by
  share), scrap parcels with a greeting, code duels live or time-shifted, ranking and “ether”.
- **Pace:** 20 power per calendar day. Map: `W A S D` or arrows drive, `B` builds a relay, `X` fires at the jammer,
  `C` goes to the bunker.

## Spurlos (Traceless)

You are a hacker in a city whose old data network is hardly guarded. Take contracts, plan a chain of relays, break
password, firewall and encryption, and wipe your logs before the trace finds you.

- **Daily life:** 30 actions a day. Main menu: workshop (upgrade the rig: 6 components, 5 tools, wear, power bill),
  contract board, net (24 servers in 6 regions), data and fence, pub (rumours, 80 % true), defence and relay, team,
  player market, radio (chat), mail, ranking, campaigns, eternal list, help.
- **Real-time hack scene:** bypass defences, wipe logs, cut relays, disconnect. A calm mode for slow connections
  (trace half as fast, loot 70 %).
- **Multiplayer:** attacks on other rigs, even while the owner is offline (the owner sets the defence beforehand; loot
  at most 10 % of their credits, newcomer protection, daily limits). Share your rig as a relay, teams of up to 6 with
  a treasury, a player market for data (5 % fee).
- **Season:** a “winter” lasts 75 days. If everybody together collects 120 report pages from the corporate
  campaigns the net is saved, otherwise the Great Shutdown comes. Then a week of thaw and a soft reset.
- **Sysop:** `python3 doors/spurlos/spurlos.py --admin status|end|restart|days N|export NAME|delete NAME`. Check the
  balance with `python3 doors/spurlos/simulate.py 30 75`.
- **Privacy:** only the handle and game values are stored, no names, e-mail or IP addresses. Players see what is
  stored under Help `D` and delete everything under Help `X`.

The games are meant for a Telnet/SSH terminal of at least 80×24; in ASCII mode everything appears without special
characters. Time follows the server clock.
