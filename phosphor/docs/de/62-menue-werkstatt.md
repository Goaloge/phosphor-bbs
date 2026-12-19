# Menü-Werkstatt: ein eigenes Menü bauen

Ziel: ein Untermenü „Spielwiese“ im Hauptmenü mit Doors, Top-Listen und einer Infoseite.

## Wie Menüs funktionieren
Ein Menü ist eine Liste von Punkten. Jeder Punkt hat eine **Taste**, einen **Text** und eine **Aktion**. `goto:name` öffnet ein anderes Menü, `back` kehrt zurück. Alle Aktionen stehen in der Menübefehle-Referenz.

## In der Oberfläche
1. Menüs → neues Menü mit der Kennung `spiel`, Titel „Spielwiese“ und „Playground“.
2. Punkte anlegen:

| Taste | Text | Aktion |
|---|---|---|
| `G` | Doors | `doors` |
| `T` | Top-Listen | `toplists` |
| `I` | Info | `show:spiel` |
| `Q` | Zurück | `back` |

3. Speichern. Dann im Menü `main` einen Punkt mit freier Taste anlegen, zum Beispiel `X`, Aktion `goto:spiel`.

## Als Datei
Dasselbe in `instance/themes/default/menus.json`. Ergänzt du dort Menüs von Hand, gehören die Texte in `lang/de.json` und `lang/en.json` daneben:

```json
{"spiel": {"title": "menu.spiel.title", "items": [
  {"key": "G", "text": "menu.spiel.doors", "action": "doors"},
  {"key": "Q", "text": "menu.spiel.back", "action": "back"}
]}}
```

## Prüfen
```bash
python3 -m phosphor menucheck --dir instance
```

## Verfeinern
- **Nur für manche:** Stufe (`level`) oder Ausdruck (`acs`) am Punkt.
- **Begrüßung beim Betreten:** `on_enter` mit `show:spiel,nopause`.
- **Mehrere Schritte:** `show:regeln,nopause;doors`.
- **Eigenes Bild:** im ANSI-Editor zeichnen, als `screen` eintragen und den Punkten `x` und `y` geben.

## Weitere Möglichkeiten

- **Als neues Menü kopieren:** Im geöffneten Menü legt der Knopf eine Kopie unter einer neuen Kennung an, mit allen Punkten und Texten. Praktisch, um ein eingebautes Menü als Vorlage zu nehmen, ohne es zu ändern.
- **Farbe des Auswahlbalkens** pro Menü (`"bar"`), dazu pro Punkt „Balken“ (`"hl"`). Die Reihenfolge der Stufen steht im Handbuch unter „Themes“.
- Die Menüprüfung (`menucheck`) kennt `bar` und meldet einen ungültigen Wert.

## Funktionen wählen, Menüwechsel und Mystic-Kürzel (ab 0.52.0)

- **Funktion aussuchen:** Bei jedem Menüpunkt öffnet **„Aktion wählen …“** eine Liste aller Funktionen der BBS, nach Gruppen und mit Beschreibung. Es gibt eine Suche (Name, Beschreibung oder Mystic-Kürzel). Aktionen mit Parameter fragen danach: bei `goto` und `gosub` wählst du das Zielmenü aus deinen Menüs. Mit dem Häkchen „anhängen“ kommt die Aktion zu den vorhandenen hinzu (mit `;` getrennt).
- **Zwischen Menüs wechseln:** `goto:Menü` (Mystic: `GO`) öffnet ein Menü, `gosub:Menü` (`GS`) auch, und `back` (`GR`) kehrt zurück. Der Hauptbuchstabe zum Beispiel für die Dateien ist nur eine Taste am Menüpunkt: `F` mit der Aktion `file_areas` springt direkt in die Dateibereiche, `F` mit `goto:files` öffnet das Dateimenü.
- **Ein Spiel direkt starten:** `door:KENNUNG` startet ein Door ohne die Liste, mit denselben Rechten wie in der Liste. Die Kennung steht unter „Doors“.
- **Mystic-Kürzel:** Statt des Namens darfst du das Kürzel schreiben, auch klein: `GO:main`, `FA`, `MN;MQ`. Die Zuordnung zur nächstliegenden Aktion der BBS:

| Kürzel | Aktion | Kürzel | Aktion |
|---|---|---|---|
| `GO` | goto | `MA`, `MR` | msg_areas |
| `GS` | gosub | `MC` | mail |
| `GR` | back | `MS` | msg_search |
| `GH`, `GI` | logout | `MN` | msg_newscan |
| `GD`, `GV` | show | `MQ` | msg_quickscan |
| `GL` | callers | `MD` | msg_pointers |
| `GU` | userlist | `MZ` | msg_scan_areas |
| `GN` | oneliners | `MW` | email_send |
| `GP`, `NC` | chat | `ML` | nodelist |
| `G?` | help_manual | `OD`, `OU`, `OS` | qwk_download, qwk_upload, qwk_areas |
| `GA` | gallery | `NS` | node_msg |
| `GE` | edit_profile | `NW` | who |
| `BL`, `BS`, `BA` | bbslist | `TD`, `TW` | timebank |
| `IT` | telnet | `VV`, `VN`, `VR` | poll |
| `FA`, `FL` | file_areas | `VA`, `VD` | adm_polls |
| `FN` | file_newscan | `FD`, `QL` | file_queue |
| `FS` | file_search | `F1` | file_massupload |
| `FF` | file_master | `UF`, `XV`, `AE` | twit_list, verify_email, edit_signature |

Kürzel für Skripte (MPL, Python) und DOSXTRN gibt es nicht; Mystics Semaphore-Befehl `!C` entspricht hier `semaphore:name` (Löschen mit `semaphore:-name`, Prüfen gibt es nicht). Doors starten mit `door:KENNUNG`.

## Die Spieleliste ist ein Menü

Die Liste unter `[G]` Doors ist ein Menü wie jedes andere: In der Liste der Menüs steht **doors** (eingebaut). Dort stellst du ein:

- **ANSI-Datei:** `doors_menu` (Vorgabe). Mit „Auf dem Bild anordnen …“ siehst du das Bild und die Plätze der Spiele.
- **Spiele des Anrufers einfügen:** Die Doors, die der Anrufer sehen darf (Stufe, Gruppen, nicht ausgeblendet), erscheinen als Menüpunkte mit ihrer Taste und `door:Taste` als Aktion. Neue Doors tauchen von selbst auf.
- **Spalten, erste Zeile, Zeilen je Spalte, Breite:** Aus ihnen ergeben sich die Plätze, Vorgabe 4 und 42, ab Zeile 5, fünf Zeilen, Breite 34. Im Anordnungsfenster sind die Plätze gelb gestrichelt. Mehr Spiele als Plätze erscheinen in der Liste ohne Bild.
- **Jedes Spiel als eigener Punkt:** Der Knopf **Alle Spiele als Punkte einfügen** (unter der Punkteliste) macht aus jedem Door der Door-Verwaltung einen ganz normalen Menüpunkt (Taste, Text, `door:Taste`, Stufe, Zugriffs-Ausdruck, Stelle im Bild). Du kannst sie umbenennen, anders belegen, mit „Auf dem Bild anordnen …“ verschieben oder löschen. Danach ist „Spiele des Anrufers einfügen“ aus; neue Doors musst du dann selbst als Punkt ergänzen (der Knopf fügt nur fehlende hinzu). Ausgeblendete Doors und Gruppen-Beschränkungen übernimmt der Knopf nicht: Ein Door, das der Anrufer nicht starten darf, meldet beim Wählen, dass es keins gibt.
- **Eigene Stelle für ein Spiel:** in `doors.json` beim Door `"x"`, `"y"` (und `"width"`) setzen; dann steht es dort statt am nächsten freien Platz.
- **Weitere Punkte:** Du kannst dem Menü eigene Punkte geben (zum Beispiel „Zurück“ mit der Taste Q und der Aktion `back`, oder `goto:...`); sie stehen unter den Spielen. Ein Spiel mit derselben Taste wie ein fester Punkt weicht diesem.

Ohne ANSI-Datei zeichnet die BBS die Spiele als Liste. Wer ein eigenes Theme hat, kopiert das Menü „doors“ in sein Theme und ändert es dort; ohne eigenes Menü gilt das eingebaute.

## Punkte auf dem Bild anordnen

Hat ein Menü eine ANSI-Datei, öffnet **Auf dem Bild anordnen …** (unter der Punkteliste) das Bild mit allen Punkten des Menüs:

- Links einen Punkt wählen (● = hat schon eine Stelle, ○ = noch keine), dann auf das Bild klicken: Der Punkt landet dort.
- Ein Kästchen auf dem Bild lässt sich mit der Maus **verschieben**. „Schmaler“ und „Breiter“ ändern die Breite, „Von der Stelle nehmen“ löst den Punkt vom Bild.
- **Übernehmen** trägt Spalte und Zeile (x, y, ab 1) in die Punkte des Editors ein. Gespeichert wird erst mit „Speichern“ im Editor.

So legst du einen neuen Punkt (zum Beispiel „MRC Chat“ mit der Aktion `door:C`) an: „+ Punkt“, Taste, Text und Aktion eintragen, dann auf dem Bild an eine freie Stelle setzen. Ohne ANSI-Datei bleibt es bei der Liste, die die BBS selbst zeichnet.

## Farben und Tasten

- **Taste (Hotkey):** das Feld „Taste“ am Menüpunkt, ein Zeichen. Du kannst jede Taste frei vergeben, auch Zahlen und Zeichen.
- **Farbe des Punkts:** am Menüpunkt „Farbe“, zum Beispiel `|07` oder `|14`.
- **Farbe des Auswahlbalkens:** für alle in **Einstellungen → Farbe des Auswahlbalkens** (`bar_color`), für ein Menü im Menü-Editor, für einen Punkt im Feld „Balken“. Jeder Anrufer kann sie selbst im Profil ändern (Aktion `set_bar_color`); seine Wahl geht vor.
