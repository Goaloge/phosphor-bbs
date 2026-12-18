# Referenz: menus.json, doors.json, Farbcodes

## menus.json: Menü

| Feld | Bedeutung |
|---|---|
| `title` | Schlüssel des Titeltextes in `lang/*.json` |
| `items` | Liste der Menüpunkte |
| `on_enter` | Befehle, die bei jedem Betreten einmal laufen |
| `timer` | `{"seconds": 60, "action": "..."}`: läuft nach einer Ruhepause |
| `screen` | ANSI-Bild aus `screens/` statt der Textliste |
| `art_labels` | `true`: die BBS schreibt die Punkte selbst auf das Bild |
| `prompt_y` | Zeile (1 bis 255) für den Cursor |

## menus.json: Menüpunkt

| Feld | Bedeutung |
|---|---|
| `key` | Taste (Pflicht) |
| `text` | Schlüssel des Textes in `lang/*.json` |
| `action` / `actions` | ein oder mehrere Befehle, siehe Menübefehle-Referenz (Pflicht) |
| `level` | Mindeststufe |
| `acs` | zusätzlicher Zugriffs-Ausdruck |
| `x`, `y` | Lage auf dem ANSI-Bild (immer beide) |
| `width` | Breite des Balkens |
| `fg`, `hl`, `keyfg` | Farbe normal, markiert, Taste |

## doors.json: ein Eintrag je Door

| Feld | Bedeutung |
|---|---|
| `key` | Taste, nur Buchstaben und Ziffern (Pflicht) |
| `name` | angezeigter Name (Pflicht) |
| `command` | Argumentliste (Pflicht, außer bei DOS) |
| `type` | `dos` für DOS-Doors |
| `dos_dir`, `dos_command` | Spielordner und Startbefehl (Pflicht bei DOS). Am besten relativ zur Instanz, z. B. `doors/lord` |
| `dosbox` | Pfad zu DOSBox-X, leer = automatisch suchen |
| `window` | DOSBox-Fenster zeigen |
| `cwd` | Arbeitsordner |
| `pty` | Pseudo-Terminal (macOS/Linux) |
| `echo` | Eingabe mitschreiben |
| `encoding` | `utf8` (Standard) oder `cp437` (Standard bei DOS) |
| `level`, `acs`, `groups` | wer das Door sieht |
| `max_minutes` | Höchstdauer je Aufruf |
| `single` | nur ein Anrufer zur Zeit |

Ein fehlerhafter Eintrag wird übersprungen und im Protokoll gemeldet.

## Farbcodes

| Code | Wirkung |
|---|---|
| `\|00` bis `\|07` | Vordergrund: schwarz, blau, grün, cyan, rot, magenta, braun, hellgrau |
| `\|08` bis `\|15` | hell: dunkelgrau, hellblau, hellgrün, hellcyan, hellrot, hellmagenta, gelb, weiß |
| `\|16` bis `\|23` | Hintergrund in der Reihenfolge von 00 bis 07 |
| `\|CL` | Bildschirm löschen |
| `\|RS` | Farben zurücksetzen |
| `\|CR` | Zeilenumbruch |
| `\|PI` | das Zeichen `\|` selbst |

## Platzhalter in Texten und Bildschirmen

| Code | Inhalt |
|---|---|
| `\|UN` | Handle des Anrufers |
| `\|RN` | echter Name |
| `\|SL` | Stufe |
| `\|LC` | Anzahl der Anrufe |
| `\|TL` | verbleibende Minuten (`--` = unbegrenzt) |
| `\|BN` | Name der BBS |
| `\|BL` | Ort der BBS (`bbs_location`) |
| `\|SY` | Name des Sysops |
| `\|ND` | Node |
| `\|OL` | Anrufer online |
| `\|UC` | Zahl der Benutzer |
| `\|DT`, `\|TM` | Datum und Uhrzeit |
