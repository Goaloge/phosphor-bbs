# Themes, Bildschirme und eigene Menüs

Eigene Dateien in `instance/themes/<name>/` überschreiben das eingebaute Theme (nur ändern, was nötig ist):

| Datei | Zweck |
|---|---|
| `menus.json` | Menüs, Hotkeys, Aktionen, Mindest-Zugriffsstufe |
| `lang/de.json`, `lang/en.json` | alle Texte (im Browser bearbeiten: Reiter „Texte“ der Steuer-Oberfläche) |
| `screens/<name>.<sprache>.ans` | Bildschirme (welcome, goodbye, news, menu_<id>) |

**Eigene Infoseiten im Menü:** Die Menüaktion `show:<name>` zeigt `screens/<name>.<sprache>.ans` (sonst `<name>.ans`) und wartet auf eine Taste. Mit `show:<name>,nopause` entfällt das Warten. Im Hauptmenü hängt so schon `R` = Regeln (`rules.de.ans`, `rules.en.ans`); eigene Seiten wie `about`, `faq` oder eine Geschichte der Box legst du genauso an, eine Zeile in `menus.json` reicht. Namen dürfen nur aus Buchstaben, Ziffern, `_` und `-` bestehen. Wie bei jedem Menüpunkt kannst du `level` und `acs` setzen. Fehlt die Datei, sieht der Anrufer eine Meldung statt eines Fehlers.

**Anzeigedateien** (`screens/`, Dateiname `name[.sprache][.w<Breite>][.v<Nr>].ans`):

- **Sprache:** `welcome.de.ans` geht vor `welcome.ans`. Die Sprache hat Vorrang vor der Breite.
- **Zufallsvarianten:** `welcome.v1.ans`, `welcome.v2.ans` … (auch `welcome.de.v1.ans`): Bei jedem Aufruf wird zufällig eine gewählt, die Datei ohne `.v` zählt mit.
- **Terminalbreite:** `welcome.w132.ans` wird nur ab 132 Spalten verwendet. Gewählt wird die größte Breite, die passt, sonst die Datei ohne Angabe (und wenn es nur breite gibt, die schmalste). Varianten und Breiten lassen sich kombinieren: `welcome.de.w132.v2.ans`. Die Breite kommt vom Terminal (Telnet-Fenstergröße, SSH oder Web), sonst gelten 80; Benutzer können sie im Profil überschreiben (`G`). Die Breite ist hier nicht auf 80 begrenzt, sonst würde `.w132` nie gewählt.
- **Neue Ereignis-Anzeigen:** `prelogin` (vor dem Anmeldedialog, ohne Pause), `login1` bis `login9` (nach der Anmeldung, der Reihe nach, jede mit „Taste drücken“), `sl<Stufe>` (die mit der höchsten Stufe bis zur eigenen, z. B. `sl50.ans` für alle ab 50, solange es kein `sl100.ans` für sie gibt) und `birthday` (am Geburtstag, nur beim ersten Anruf des Tages; wer am 29.2. geboren ist, feiert in Jahren ohne Schalttag am 28.2.). Dazu die schon vorhandenen `banner`, `welcome`, `news`, `goodbye`, `closed`, `menu_<id>` und die mit `show:<name>` aufrufbaren.

**Menüs mit mehr Möglichkeiten** (`menus.json`):

- **Mehrere Aktionen pro Punkt:** `"action": "show:regeln,nopause;goto:mail"` oder `"actions": ["show:regeln", "goto:mail"]`, bis zu 10 nacheinander. Liefert eine Aktion `back`/`return`, endet die Kette und das Menü.
- **Auto-Ausführung beim Betreten:** `"on_enter": "show:neuigkeiten"` am Menü läuft einmal bei jedem Betreten, nicht beim Neuzeichnen. Mit `;back` am Ende wird das Menü sofort wieder verlassen (nützlich als Durchgang).
- **Gosub/Return:** `gosub:<menü>` öffnet ein Menü (wie `goto`), `return` kehrt zurück (wie `back`). Menüs sind höchstens 16 Ebenen tief, danach meldet die BBS „zu tief verschachtelt“ und bleibt stabil, auch bei Kreisen.
- **Start-Menü:** `start_menu` in den Einstellungen (Standard `main`), pro Benutzer in der GUI überschreibbar. Gibt es das Menü nicht, gilt `main`.
- **Prüfung:** `python3 -m phosphor menucheck --dir instance` findet unbekannte Aktionen, fehlende Menüs und Texte, doppelte Tasten und Menüs ohne Punkte. Rückgabe 1 bei Problemen.

**Eigene Menüs und ANSI-Bilder:**

- **Im Browser:** Reiter „Menüs“ der Steuer-Oberfläche. Menü anlegen mit Kennung (`a–z`, `0–9`, `_`), Titeln in Deutsch und Englisch und Punkten (Taste, Text je Sprache, Aktion(en), Stufe, Zugriffs-Ausdruck). Eingebaute Menüs lassen sich ändern („geändert“ in der Liste) und mit „Zurücksetzen“ wieder herstellen. Gespeichert wird in `themes/<theme>/menus.json` und `lang/*.json` der Instanz, die alte Datei bleibt als `.bak`. Die BBS muss dafür nicht neu starten, es gilt bei jedem neuen Menüaufruf. Vor dem Speichern läuft `menucheck`; neue Probleme verhindern es. Ein Menü, auf das noch ein anderes verweist (`goto:`), lässt sich nicht löschen.
- **ANSI-Datei pro Menü:** `"screen": "meinbild"` im Menü nimmt `screens/meinbild.<sprache>.ans` als **ganzen Bildschirm** statt der Textliste (die gleichen Regeln wie bei Anzeigedateien: Sprache, Breite, Varianten). Punkte mit `"x"` und `"y"` (Spalte, Zeile ab 1) werden an dieser Stelle gemalt, der markierte Punkt als Balken (`"hl"`, Standard `|17|15`; `"fg"` für die Normalfarbe, `"width"` für die Breite). Mit den Pfeiltasten springt der Balken zum nächsten Punkt in dieser Richtung (am Rand läuft er herum), Enter oder die Hotkey-Taste löst aus. Punkte ohne Lage bleiben per Hotkey erreichbar. `"prompt_y"` legt fest, wo der Cursor steht. Die Datei darf UTF-8 oder klassisches CP437 sein, ein SAUCE-Block am Ende wird ignoriert. Terminals ohne ANSI und Benutzer mit „nur Hotkeys“ bekommen die normale Liste bzw. das Bild ohne Balken.

  Normal enthält die Datei auch die Texte aller Punkte, die BBS malt nur den markierten. Mit **`"art_labels": true`** im Menü ist es umgekehrt: Das Bild bleibt an den Stellen der Punkte leer, und die BBS schreibt **alle sichtbaren Punkte** selbst, mit der Taste als `[K]` davor (`"keyfg"` im Punkt für deren Farbe, Standard `|14`; `"width"` zählt mit der Taste). Dadurch passen Themes mit eigenen Texten, Sprachen und ausgeblendete Punkte (Stufe, Ausdruck) von selbst. Im Menü-Editor ist das die Einstellung „Texte von der BBS zeichnen“. Die Menüprüfung (`menucheck`) kennt beide Felder.
- **Dateien verwalten:** In der Oberfläche „+ Datei hochladen“ (Bytes bleiben unverändert, höchstens 64 KB) oder „+ Neue Textdatei“; Namen wie `bild.de.w132.ans`. Symlinks werden nie gelesen oder überschrieben.

Farben: `|00`–`|15` Vordergrund, `|16`–`|23` Hintergrund, `|CL` löschen, `|RS` Reset.
Platzhalter: `|UN` Handle, `|BN` BBS-Name, `|BL` Ort der BBS (Einstellung `bbs_location`), `|SY` Sysop, `|ND` Node, `|OL` online, `|UC` Mitglieder, `|DT` `|TM` Datum/Zeit, `|SL` Stufe.
Dateien sind UTF-8; sie werden je nach Terminal als UTF-8, CP437 oder ASCII ausgegeben.

## Kopfbilder der Seiten
Einfache Seiten haben ein Kopfbild (zwei Zeilen), das im ANSI-Editor änderbar ist. Mit ANSI ersetzt es die Titelzeile, ohne ANSI oder ohne Bild bleibt die Titelzeile. Das Standard-Theme und Gehirn bringen alle mit:

| Bild | Seite |
| --- | --- |
| `head_toplists` | Ruhmeshalle |
| `head_who` | Wer ist online |
| `head_callers` | Letzte Anrufer |
| `head_userlist` | Benutzerliste |
| `head_oneliners` | One-Liner |
| `head_poll` | Umfragen |
| `head_profile` | Meine Akte (Profil ansehen) |
| `head_nodelist` | Nodelist (die Titelzeile mit der Zahl der Knoten bleibt darunter) |
| `head_mail` | Private Post |
| `head_read` | Lesen einer Nachricht oder Post (ab 20 Zeilen Bildschirm) |
| `term_top`, `term_bottom` | Rahmen um das Browser-Terminal auf der Homepage |
| `head_stats` | Statistiken (Tage, Nachrichten, Nutzung, Jahr; die Titelzeile mit den Zahlen bleibt darunter) |
| `head_sysinfo` | Systeminformation |
| `head_timebank` | Zeitbank |
| `head_help` | Handbuch |
| `head_gallery` | ANSI-Galerie (die Seitenzeile bleibt darunter) |
| `head_sysop` | alle Seiten im Sysop-Bereich (Benutzer, Gruppen, Bereiche, Einstellungen, Knoten, Statistik, Sicherung, IP-Listen, Plugins, FidoNet; die Titelzeile bleibt darunter) |
| `head_chat` | Chat |
| `head_doors` | Türen und Spiele |
| `head_ranks` | Ränge und Stufen |
| `head_scan` | Suche nach neuen Nachrichten (Bereichsauswahl, Schnellsuche, QWK-Bereiche) |
| `head_messages`, `head_files`, `head_bbslist` | Nachrichten-, Datei- und BBS-Liste (über dem Rahmen) |

Dazu kommen die Bilder `bbs_detail` (Karte eines BBS-Eintrags) sowie `sysopchat_ring` und `sysopchat_split` (siehe Chat).

## Menü-Timer

Ein Menü kann selbst etwas tun, wenn eine Weile niemand eine Taste drückt. In `menus.json` beim Menü:

```json
"main": {"title": "menu.main.title",
         "timer": {"seconds": 60, "action": "show:tipp,nopause"},
         "items": [ ... ]}
```

- `seconds`: 5 bis 3600. `action`: jeder Befehl aus der Menübefehle-Referenz, auch mehrere mit `;`.
- Der Timer läuft je Ruhepause **einmal**. Nach dem nächsten Tastendruck zählt er wieder.
- Die Leerlaufgrenze (`idle_timeout`) gilt weiter. Liegt der Timer darüber, greift er nie.
- Im Bedienmodus „Taste + Enter“ laufen keine Timer.
- `back` verlässt das Menü, `logout` legt auf.
- Der Menü-Editor der Oberfläche zeigt den Timer nicht an, behält ihn aber beim Speichern. `menucheck` prüft ihn.

## Farbe des Auswahlbalkens

Der Balken in Menüs, Listen und der Spieleliste ist standardmäßig weiß auf blau. Sie lässt sich an drei Stellen ändern; es gilt immer die **genaueste**:

1. **Punkt** im Menü: Feld „Balken“ (`"hl"`), zum Beispiel `|20|15`.
2. **Menü** im Menü-Editor: Feld „Farbe des Auswahlbalkens“ (`"bar"` in `menus.json`).
3. **BBS** unter Einstellungen → „Farbe des Auswahlbalkens“ (`bar_color` in der Konfiguration) und das **Theme** mit dem Textschlüssel `"bar.color"` in `lang/de.json`. Die Einstellung der BBS steht vor dem Theme.

Als Wert gilt ein **Name** (`blue`, `cyan`, `green`, `red`, `magenta`, `brown`, `gray`, `black`) oder ein **Code** aus Hintergrund `|16`–`|23` und Schrift `|00`–`|15`, zum Beispiel `|20|14` (gelb auf rot). Ein ungültiger Wert wird übersprungen; es gilt dann die nächste Stufe.

## Theme-Verwaltung (ab 0.70.0)
In der Oberfläche unter **Aussehen → Themes und Sprachen**:

- **+ Neues Theme** legt ein leeres Theme an (alles kommt aus `default`) oder eine Kopie eines vorhandenen.
- **Bearbeiten** legt fest, woran **Menüs**, **ANSI-Editor** und **Texte** arbeiten. Für die Anrufer ändert sich dadurch nichts; oben auf den Seiten steht, welches Theme du gerade bearbeitest.
- **Aktivieren** macht es zum Theme der BBS, **Anrufern anbieten** stellt es zur Wahl. Beides gilt nach einem Neustart der BBS. Zusätzlich gibt es die Einstellung „Beim Verbinden nach dem Theme fragen“.
- **Löschen** verschiebt das Theme nach `data/trash/`. Das aktive Theme lässt sich nicht löschen.

## Eigene Sprachen (ab 0.70.0)
Auf derselben Seite: **+ Neue Sprache** mit Kürzel (zum Beispiel `fr`), Name und der Sprache, aus der Fehlendes kommt (Deutsch oder Englisch).

1. Unter **Texte** übersetzen. Noch nicht Übersetztes ist als „fehlt“ markiert.
2. Auf der Seite Themes und Sprachen **Anbieten**, dann die BBS neu starten.

Eigene Sprachen liegen in `lang/<Kürzel>.json` der Instanz, gelten für alle Themes und sind in der Sicherung enthalten. ANSI-Bilder für die Sprache heißen wie gewohnt, zum Beispiel `welcome.fr.ans`; fehlen sie, erscheint das Bild ohne Sprachkürzel oder das der Ersatzsprache. Das Handbuch selbst bleibt Deutsch und Englisch.

## Feiertagsbilder

Beim ersten Anruf eines Tages zeigt die BBS an Feiertagen nach der Anmeldung das Bild `holiday_<name>` des Themes und wartet auf eine Taste. Nur Terminals mit ANSI sehen es, und fehlt die Datei, passiert nichts.

| Name | Tag |
| --- | --- |
| `newyear` | 1.1. |
| `valentine` | 14.2. |
| `easter` | Ostersonntag und Ostermontag |
| `mayday` | 1.5. |
| `ascension` | Christi Himmelfahrt |
| `whitsun` | Pfingstsonntag und Pfingstmontag |
| `unity` | 3.10. |
| `halloween` | 31.10. |
| `advent1` bis `advent4` | die vier Adventssonntage |
| `nicholas` | 6.12. |
| `xmaseve` | 24.12. |
| `xmas` | 25. und 26.12. |
| `silvester` | 31.12. |

Die beweglichen Tage berechnet die BBS selbst. Fallen zwei auf denselben Tag (vierter Advent an Heiligabend), erscheinen beide.

**Eigene Tage** trägst du in `holiday_days` ein, im Backend durch Komma getrennt: `23.05 = bbsgeburtstag, 24.12-26.12 = festtage`. Die Namen bestehen aus Buchstaben, Ziffern und `_`; das Bild heißt dann `holiday_bbsgeburtstag.ans`. Zeiträume dürfen über den Jahreswechsel gehen. Regionale Feiertage wie Fronleichnam fügst du so hinzu, allerdings mit festem Datum, das du jedes Jahr anpasst.

**Bilder ändern:** Die Dateien liegen unter `screens/` im Theme und lassen sich im ANSI-Editor bearbeiten. `holiday_xmas.de.ans` und `.en.ans` gelten je Sprache. **Abschalten:** `holiday_screens`.
