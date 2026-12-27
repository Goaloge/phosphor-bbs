# Doors einrichten

Hauptmenü `[G]`. Doors stehen in `config/doors.json` (beim `init` wird ein Beispiel angelegt):

```json
[{"key": "G", "name": "Zahlenraten", "level": 10, "max_minutes": 15,
  "command": ["{python}", "-m", "phosphor.doors_examples.guess"]}]
```

- `command` ist eine Argumentliste, keine Shell. Platzhalter: `{python}` `{node}` `{handle}` `{dir}` `{dropfile}` `{door32}`.
- Pro Start gibt es einen eigenen Ordner mit **DOOR.SYS**, **DOOR32.SYS**, **CHAIN.TXT** und **DOOR.JSON** (Benutzer, Node, Restzeit, Sprache, Terminal); er wird danach gelöscht.
- **CHAIN.TXT** folgt dem WWIV-Aufbau mit 32 Zeilen für ältere Spiele; im Befehl steht sie als `{chain}` zur Verfügung. Noch nicht mit einem echten Spiel geprüft.
- `"socket": true` (nur macOS/Linux, ab 0.53.0) gibt dem Programm statt Pipes ein **Socket-Handle**, wie Mystic es tut: Die Nummer steht in `DOOR32.SYS` (Zeile 2) und als Platzhalter `{socket}`. Nötig für Door32-Programme, die ein Handle erwarten, zum Beispiel uMRC. Eingaben gehen roh durch (Enter ist CR). Mit `"encoding": "cp437"` für ANSI-Programme.
- `"pty": true` (nur macOS/Linux) startet das Programm an einem Pseudo-Terminal, nötig für curses-Programme. Ohne `pty` laufen Pipes überall; dann schreibt das BBS die Eingabe mit (`"echo": false` schaltet das ab) und wandelt Enter in LF um.
- `"encoding": "cp437"` für klassische ANSI-Doors; die Ausgabe wird auf den Zeichensatz des Anrufers umgesetzt.
- Das Programm bekommt nur eine minimale Umgebung (PATH, TERM, LANG, `PHOSPHOR_*`), nicht die Variablen des BBS. Es endet, wenn der Anrufer auflegt oder die Zeit abläuft. Native DOS-Doors brauchen einen Emulator (DOSBox) in `command`; das ist nicht mitgeliefert.
- **Doors laufen mit den Rechten des BBS-Prozesses** – nur Programme aus vertrauenswürdiger Quelle eintragen.

## Bild im Spielemenü

Liegt im Theme eine Datei `screens/doors_menu.ans` (auch `.de`/`.en`), schreibt die BBS die Spieleliste hinein: je fünf Zeilen ab Zeile 5 in Spalte 4 und 42, Eingabe in Zeile 24. Ohne ANSI, in Fenstern unter 80 × 24 oder bei mehr als zehn Spielen erscheint die schlichte Liste.

## Weiter zu anderen BBSen (ausgehendes Telnet)

Lege im Menü-Editor einen Punkt mit der Aktion `telnet:host:port` an, zum Beispiel `telnet:bbs.example.org:23`. Spricht die Gegenseite UTF-8, hänge `,utf8` an; sonst wird CP437 angenommen. Ziele aus der BBS-Liste lassen sich mit der Taste `D` anwählen (siehe dort); dafür gilt die Sperre interner Adressen, im Menü darfst du dagegen jedes Ziel eintragen.

- Der Anrufer trennt mit Strg-] und landet wieder in deiner BBS.
- Nach 10 Minuten ohne Eingabe oder am Ende seiner Online-Zeit trennt die BBS.
- Anrufer können selbst keine Adresse eingeben.
- Telnet ist unverschlüsselt: Was der Anrufer drüben eintippt, auch ein Passwort, geht im Klartext durchs Netz.

**Umzug auf einen anderen Rechner:** Die Sicherung enthält die Ordner unter `doors/`. Steht in `dos_dir` ein relativer Pfad (`doors/name`), läuft das Spiel nach dem Einspielen ohne Nacharbeit. DOSBox-X muss dort installiert sein. Spiele, die außerhalb der Instanz liegen, werden nicht mitgesichert.

## Reihenfolge und Sichtbarkeit

In der Steuer-Oberfläche steht unter **System → Doors** oben die Karte „Reihenfolge und Sichtbarkeit“:

- Mit **▲** und **▼** schiebst du ein Spiel nach oben oder unten. Genau in dieser Reihenfolge erscheinen die Spiele im Menü der BBS (im Themenbild von oben nach unten, in Spalten zu je fünf).
- Die Spieleliste ist ein Menü („doors“ in der Menü-Werkstatt): Bild, Plätze, Tasten und Farben stellst du dort ein. `"x"`, `"y"` und `"width"` im Door-Eintrag legen die Stelle eines Spiels im Bild fest.
- „**im Menü zeigen**“ blendet ein Spiel aus, ohne es zu löschen (`"hidden": true` in `doors.json`). Anrufer sehen es nicht mehr; Einstellungen und Spielordner bleiben erhalten.
- Eine **doppelt vergebene Taste** wird rot markiert. Gespeichert wird erst, wenn jede Taste nur einmal vorkommt.

Danach „Prüfen & speichern“. Die Änderung gilt beim nächsten Öffnen des Spielemenüs.

## Wenn ein Spiel im Menü fehlt

System → Doors zeigt oben **Hinweise zum Door-Menü**: eine schon belegte Taste, ein fehlender fester Menüpunkt (dann unter „Menüs“ einen Punkt mit `door:Taste` ergänzen), mehr Spiele als Plätze im Bild oder ein Menüpunkt für ein Door, das es nicht gibt. Die Hinweise erscheinen beim Öffnen der Seite und nach dem Speichern.

## Spiele auf einem anderen Server (RLogin, DoorParty)

System → Doors → **+ Neue Door**, Art **Anderer Server (RLogin)**. Die BBS startet dabei kein Programm, sie reicht den Anrufer weiter. Für DoorParty brauchst du zuerst eigene Zugangsdaten: auf `bbs.throwbackbbs.com` anmelden und im Hauptmenü **apply for DoorParty!** wählen.

| Feld | DoorParty |
|---|---|
| RLogin-Server / Port | `dp.throwbackbbs.com` / `513` |
| System-Kürzel | von DoorParty, ohne eckige Klammern |
| Spiel-Kennung | zum Beispiel `bordello` oder `lord`, leer für das Menü |
| SSH-Tunnel: Server / Port | `dp.throwbackbbs.com` / `2022` |
| SSH-Benutzer / Passwort | von DoorParty |

- Der Tunnel braucht das Paket `asyncssh`. Beim ersten Verbinden merkt sich die BBS den Schlüssel des Servers (`config/rlogin_hostkey_…`); ändert er sich, verbindet sie nicht mehr. Lösche die Datei nur, wenn der Betreiber den Wechsel bestätigt.
- Jeder Benutzer bekommt ein eigenes, festes Passwort beim Spieleserver. Es wird aus `config/rlogin_secret` abgeleitet. Die Datei gehört in die Sicherung: Ohne sie erkennt der Server deine Benutzer nicht wieder.
- Das SSH-Passwort steht im Klartext in `config/doors.json`.
