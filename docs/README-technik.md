# Phosphor BBS

Telnet-Mailbox im Stil von Mystic BBS – reines Python (ab 3.9), **keine Abhängigkeiten**.
Läuft auf macOS, Linux, Windows, Raspberry Pi und in Docker. Oberfläche: Deutsch und Englisch.
Konzept und Roadmap: [KONZEPT.md](../KONZEPT.md).

## Handbuch

Das ausführliche Handbuch ist eingebaut (Deutsch und Englisch, umschaltbar): in der Steuer-Oberfläche unter **Hilfe → Handbuch**, in der BBS im Hauptmenü mit `H`, auf der Kommandozeile mit `python3 -m phosphor wiki` (`wiki --export ordner` schreibt HTML). Die Kapitel liegen in `phosphor/docs/de` und `docs/en`; Einstellungen, Menüs und Befehle erzeugt das Programm selbst. Änderungen je Version: `phosphor/docs/*/CHANGELOG.md`, neue Version mit `python3 tools/release.py X.Y.Z`.

## Schnellstart

```bash
python3 -m phosphor init      # legt ./instance an und fragt das Sysop-Passwort ab (Namen: --name "Meine Box" --sysop Chef)
python3 -m phosphor run       # startet auf Port 2323
```

Anrufen: `telnet localhost 2323` (oder SyncTERM/NetRunner/PuTTY im Telnet-Modus).
Neue Benutzer tippen beim Login `NEW` (bzw. `NEU`).

Windows: `py -m phosphor init` / `py -m phosphor run`.

`init` ändert eine schon eingerichtete Instanz **nie**. Gibst du bei einer bestehenden Instanz `--name` oder `--sysop` an, die vom gespeicherten Wert abweichen, sagt `init` das ausdrücklich („wurde NICHT übernommen“). Name und Sysop änderst du dann in der Steuer-Oberfläche (Einstellungen) oder in `config/bbs.json`; ein vorhandenes Sysop-Konto wird dadurch nicht umbenannt.

### Docker

```bash
docker build -t phosphor .
docker run -d -p 2323:2323 -v phosphor-data:/data -e PHOSPHOR_SYSOP_PASSWORD=geheim123 phosphor
```

## Steuer-Oberfläche (GUI)

Alles Wichtige ohne Kommandozeile: BBS starten/stoppen, Einstellungen bearbeiten, Protokoll lesen, sichern.

Die Oberfläche läuft als **eigene App** in einem eigenen Fenster, ohne Browser und Adressleiste:

```bash
python3 -m phosphor app          # eigenes Fenster; Instanz-Ordner mit --dir
python3 -m phosphor gui          # nur der Server, öffnet den Browser (wie früher); fester Port mit --port
```

- **macOS:** `python3 -m phosphor app` (oder ein Doppelklick auf `Phosphor starten.command`) baut beim ersten Mal die App `Phosphor.app` im Projektordner, mit dem Swift-Compiler, der zu Xcode bzw. den Command Line Tools gehört. Es wird nichts heruntergeladen. Danach öffnet sie sich per Doppelklick wie jede andere App (Dock-Symbol, Fenster merkt sich Größe und Lage, ⌘O wählt eine andere Instanz, ⌘+ ⌘- ⌘0 zoomen, ⌘R lädt neu). Schließt du das Fenster, endet nur die Oberfläche, die BBS läuft weiter. Neu bauen: `tools/build_mac_app.sh`.
- **Windows und Linux:** `Phosphor starten.bat` bzw. `phosphor-gui.sh` öffnen ein eigenes Fenster, wenn das Python-Paket `pywebview` installiert ist (`pip install pywebview`, unter Linux zusätzlich GTK oder Qt). Ohne das Paket öffnet sich der Browser wie bisher. Dieser Weg ist geschrieben, aber **nicht getestet**.
- Der Port der Oberfläche ist je Instanz fest (aus dem Pfad abgeleitet), damit die Einstellungen der Oberfläche (Design) erhalten bleiben. Ist er belegt, nimmt sie einen freien.

Beim ersten Start fragt die Oberfläche nach BBS-Name, Sysop und Passwort und richtet die Instanz ein.

**Bedienung:** Links die Seitenleiste in Gruppen (Übersicht · Benutzer & Bereiche · Aussehen · System). **Suchen** (⌘K bzw. Strg K, oder `/`) springt zu Reitern, einzelnen Einstellungen (das Feld wird markiert) und Aktionen wie „BBS neu starten“ oder „Sicherung jetzt erstellen“. „Design“ schaltet zwischen Automatisch, Hell und Dunkel (wird gemerkt). Dialoge sind per Tastatur bedienbar (Esc schließt, Tab bleibt im Dialog), und Rückfragen sind eigene Dialoge, Standard ist immer „Abbrechen“. In schmalen Fenstern wird die Seitenleiste zur Leiste oben.

- **Übersicht:** Starten, Stoppen, Neu starten, **Lokal anrufen** (siehe „Lokaler Login“), Zahlen (online, Benutzer, Nachrichten, Dateien, Anrufe heute), **Wer ist online** mit Knoten, Name, Zugang, Adresse, Dauer und Bereich und einem **Trennen**-Knopf, **Aufmerksamkeit** (Warnungen mit „Öffnen“), letzte Anrufer und aktive Ports. Die Online-Liste liefert die BBS selbst (`data/online.json`, alle paar Sekunden); Trennen läuft über eine Anfrage in `data/control/`, die die BBS innerhalb von 2 Sekunden ausführt und nur dann, wenn am Knoten noch derselbe Anrufer sitzt. Warnungen gibt es für: fehlendes Mail-Relay bei eingeschalteter E-Mail-Bestätigung, fehlendes oder ablaufendes TLS-Zertifikat, Telnet ohne Verschlüsselung im Netz, SSH ohne `asyncssh`, Web-Terminal von außen, keine oder alte Sicherung (über 7 Tage), wartende Uploads und BBS-Listen-Vorschläge, wenig freien Platz. Läuft die BBS außerhalb der Oberfläche (Terminal, Docker), zeigt die Übersicht sie trotzdem als online und weist darauf hin.
- **Benutzer:** Liste mit Suche; pro Benutzer Stufe, Sprache, Stammdaten, Sperre, Limits (Minuten, Download-MB, Ratio-Faktor, Ratio-Befreiung), Gruppen, Passwort setzen, Guthaben ändern, Konto löschen (anonymisiert, Beiträge bleiben) und neue Benutzer anlegen. Der letzte aktive Sysop lässt sich nicht sperren, herabstufen oder löschen.
- **Gruppen:** anlegen, ändern, löschen; Ratio-Faktor, Befreiung, Zusatzminuten und Zusatz-Download-MB; Mitglieder per Häkchen.
- **Bereiche:** Nachrichten- und Dateibereiche als **Ordnerbaum** (siehe unten): Ordner und Unterordner anlegen, mit ▲ ▼ sortieren, Bereiche und Ordner verschieben, Stufen, Zugriffs-Ausdrücke (werden geprüft und mit Fehlerposition abgelehnt), Gratis-Downloads und Beschränkung auf Gruppen einstellen. Löschen geht nur bei leeren Bereichen und Ordnern. Das Kürzel eines Bereichs lässt sich nach dem Anlegen nicht mehr ändern.
- **Menüs:** Menü-Editor (siehe „Eigene Menüs und ANSI-Bilder“): eigene Menüs anlegen, eingebaute ändern oder zurücksetzen, ANSI-Dateien hochladen oder als Text anlegen.
- **Texte:** Texteditor für alle Texte der BBS (Deutsch und Englisch nebeneinander). Mit Suche (Schlüssel oder Text), Filter nach Bereich und „nur geänderte“. Ein Klick öffnet den Editor mit **Farbwähler** (|00–|15 Vordergrund, |16–|23 Hintergrund; ein Klick setzt den Code an die Textstelle, markierter Text bleibt erhalten), Knöpfen für die Platzhalter (`|UN`, `|BN` … und die `{platzhalter}` dieses Textes) und einer **Vorschau** im 80-Spalten-Terminal mit Beispielwerten. Gespeichert wird nur, was geändert ist, als Überschreibung in `instance/themes/<Theme>/lang/<sprache>.json`; das eingebaute Theme bleibt unberührt. „Standardtext einsetzen“ holt den eingebauten Text ins Feld, „Auf Standard zurücksetzen“ verwirft die Änderung. Geprüft wird vor dem Speichern: keine Steuerzeichen, höchstens 2000 Zeichen, nur die Platzhalter, die der Text schon hat, ausgewogene Klammern. Unbekannte Farbcodes (zum Beispiel `|99`) warnen nur. **Die laufende BBS liest geänderte Texte, Menüs und Bilder innerhalb weniger Sekunden selbst neu, auch für Angemeldete, ein Neustart ist nicht nötig.** Ist eine Datei kaputt, bleibt der alte Stand aktiv, bis sie repariert ist (Eintrag im Audit-Log).
- **Umfragen:** Voting Booth verwalten. Neue Umfrage mit Frage, 2 bis 10 Antworten (eine pro Zeile) und Mindeststufe; ein Klick auf eine Umfrage zeigt die Ergebnisse als Balken (nur Summen, nie wer wie gestimmt hat) und bietet „Umfrage beenden/wieder öffnen“ und Löschen samt Stimmen. Höchstens 50 offene Umfragen.
- **BBS-Liste:** Reiter „Wartend“ und „Freigegeben“ mit Zähler. Vorschläge von Benutzern prüfen, bei Bedarf ändern und mit „Freigeben“ übernehmen (geänderte Felder werden dabei mitgespeichert), eigene Einträge anlegen, ändern und löschen. Adressen werden wie in der BBS geprüft (Hostname oder IP, Port 1–65535, keine doppelten Adressen), höchstens 2000 Einträge.
- **Einstellungen:** alle Felder aus `bbs.json` in Gruppen, mit Hilfetext und Prüfung (Zahlenbereiche, Uhrzeiten, doppelte Ports, Sprachen). Fehler erscheinen direkt am Feld, gespeichert wird erst, wenn alles stimmt. „Speichern & neu starten“ übernimmt die Änderungen sofort.
- **FidoNet und Doors:** Eingabefelder statt Text (FidoNet → Server, Echomail, Dateien & FREQ; System → Doors). Vor dem Speichern wird mit dem echten Lader der BBS geprüft; die alte Datei bleibt als `.bak` erhalten.
- **Protokoll:** `bbs.log`, `audit.log` und die Start-Ausgabe, aktualisiert sich selbst.
- **Werkzeuge:** Sicherung jetzt, TLS-Zertifikat erzeugen, Passwort zurücksetzen (nur bei gestoppter BBS).

Die BBS läuft als eigener Prozess und bleibt an, wenn du die Oberfläche beendest (Strg-C im Terminal); beim nächsten Öffnen findet die Oberfläche sie wieder (`data/gui.pid`). **Sicherheit:** Die Oberfläche lauscht nur auf `127.0.0.1`, die Adresse enthält ein zufälliges Token, das bei jedem Start neu entsteht; Host- und Origin-Prüfung schützen vor fremden Webseiten. Gedacht für den Rechner, auf dem die BBS läuft. Für den Zugriff von einem anderen Rechner nimm einen SSH-Tunnel (`ssh -L 8765:127.0.0.1:8765 …` mit `--port 8765`), nie eine Freigabe im Netz. Die Verwaltung schreibt direkt in die Datenbank, auch bei laufender BBS, und protokolliert jede Änderung mit `[GUI]` im `audit.log`. **Sperren und Löschen trennen angemeldete Anrufer automatisch:** Die BBS prüft alle 2 Sekunden die Konten der angemeldeten Anrufer gegen die Datenbank (`Server.check_accounts`), zeigt einen Hinweis („Dein Konto wurde vom Sysop gesperrt“ bzw. „Dieses Konto existiert nicht mehr“) und legt auf. Mitten in einer Dateiübertragung kommt kein Hinweis, damit der Datenstrom nicht gestört wird. Eine geänderte Stufe gilt für laufende Anrufer sofort (ein herabgestufter Sysop verliert das Sysop-Menü). Andere Änderungen (Gruppen, Limits, Sprache) bemerken Angemeldete teils erst beim nächsten Anruf. Die Prüfung steht im Audit-Log (`account watch: disconnected ...`) und läuft nur, solange die BBS läuft. Nicht enthalten: Wiederherstellen aus Sicherung (BBS stoppen, dann `python3 -m phosphor restore`), Dateien freigeben/löschen und Nachrichten moderieren (Sysop-Menü der BBS) und `plugins`-Einstellungen (nur per Datei).

## Lokaler Login (ohne Passwort, nur auf diesem Rechner)

Als Sysop direkt in die eigene BBS, ohne Telnet-Programm und ohne Passwort tippen zu müssen. Es gibt zwei Wege, beide bei **laufender** BBS:

```bash
python3 -m phosphor local --dir instance            # Sysop-Konsole im Terminalfenster (macOS/Linux)
python3 -m phosphor local --dir instance --user alice   # als anderes Konto
```

- **Terminal:** Der Befehl öffnet eine echte Sitzung (sie erscheint in „Wer ist online“, Chat, Spy und Limits gelten wie bei jedem Anrufer). Tastatur, Pfeiltasten und Fenstergröße werden durchgereicht; die Sprache kommt aus dem Konto, der Zeichensatz aus deinem Terminal (UTF-8, CP437, sonst ASCII). Beenden: normal abmelden oder **Strg-]** (trennt sofort). Ohne Terminalfenster, bei abgeschaltetem Telnet-Port oder ohne laufende BBS bricht der Befehl mit einer klaren Meldung ab.
- **GUI:** Auf dem Reiter „Start“ öffnet **📞 Lokal anrufen** das Web-Terminal in einem neuen Browserfenster, schon als Sysop angemeldet. Ist das Web-Terminal aus, fragt die GUI vorher, ob sie es einschalten darf (nur für diesen Rechner, freier Port ab 8080, die BBS startet dabei neu).

**Sicherheit:** Beide Wege nutzen ein **einmaliges Ticket**. Es entsteht als Datei in `data/local/` (nur für den Besitzer lesbar, nur als SHA-256 gespeichert), gilt 60 Sekunden und lässt sich genau einmal einlösen. Die BBS löst Tickets **nur für Verbindungen von 127.0.0.1/::1** ein, nie über das Netz. Wer nur die Telnet- oder Web-Ports erreicht, kann keine Datei im Instanz-Ordner anlegen und hat daher nie ein Ticket. Gesperrte Konten und das interne Netzwerk-Konto werden abgewiesen, höchstens 20 Tickets liegen gleichzeitig offen. Hinter einem **Reverse-Proxy auf demselben Rechner** (der alle Besucher als 127.0.0.1 weitergibt) ist ein Ticket trotzdem nur mit Dateizugriff auf den Server nutzbar. Abschalten: `local_login` in den Einstellungen (Zugänge) oder `"local_login": false` in `bbs.json`. Das Ticket steht in der Adresse des Browserfensters (`#local=…`) und wird von der Seite sofort wieder entfernt.

## Ordner für Nachrichten- und Dateibereiche

Beide Basen sind als Baum aufgebaut: **Ordner** enthalten Unterordner (beliebig tief) und Bereiche. Verwaltet wird das im Reiter „Bereiche“ der Steuer-Oberfläche.

- **Anrufer** sehen im Menü eine nummerierte Liste: erst die Ordner (`[+] Name`, mit der Summe aus Beiträgen bzw. Dateien und neuen Einträgen darunter), dann die Bereiche. Eine Zahl öffnet den Ordner oder liest den Bereich, der Pfad steht darüber (`Pfad: Technik / Linux`), **Enter** geht eine Ebene höher und auf der obersten Ebene zurück ins Menü.
- **Sortierung:** In jeder Ebene stehen erst die Unterordner, dann die Bereiche, jeweils in der eingestellten Reihenfolge. Neue Einträge kommen ans Ende; ▲ ▼ ändert die Reihenfolge, „Liegt in“ verschiebt Ordner oder Bereiche samt Inhalt.
- **Zugriffsrechte pro Ordner:** Sichtstufe, Gruppen und Zugriffs-Ausdruck (wie bei Bereichen). Sie gelten für **alles darunter**: Ein Bereich ist nur sichtbar, wenn er selbst und alle Ordner darüber die Regeln erfüllen. Das gilt überall, auch bei Suche, „Neue Dateien“, Nachrichtensuche, QWK und NNTP. Sysops (200+) sehen alles.
- Normale Benutzer sehen nur Ordner, in denen mindestens ein für sie sichtbarer Bereich liegt; leere Ordner sieht nur der Sysop.
- Ordner gibt es getrennt für Nachrichten und Dateien. Bestehende Bereiche liegen nach dem Update auf der obersten Ebene (Datenbank-Update läuft beim Start von selbst). Die Ordner lassen sich auch **im Sysop-Menü der BBS** pflegen (`S` → `M` für Nachrichten, `F` für Dateien): Zahl öffnet Ordner oder Bereich, `O` legt einen Ordner an, `N` einen Bereich (im aktuellen Ordner), `E` bearbeitet den geöffneten Ordner (Name, Lesestufe, Gruppen, ACS, Verschieben, Löschen), `U1`/`D1` sortiert Eintrag 1 hoch oder runter, `M1` verschiebt ihn in einen anderen Ordner, Enter geht eine Ebene höher.
- Löschen geht nur bei leeren Ordnern. Eine Datenbank, die zwei Programme gleichzeitig öffnen (BBS und Oberfläche), wird beim Update nur einmal umgebaut.

## Konfiguration

`instance/config/bbs.json` – Name, Port, Sprachen, Limits, Sperrzeiten (siehe `phosphor/config.py`).

## Nachrichten schreiben (Vollbild-Editor)

Mit ANSI und einem Fenster ab 40 × 12 Zeichen öffnen Nachrichten und private Post einen Vollbild-Editor mit Wortumbruch. Pfeile, Pos1, Ende und Bild auf/ab bewegen den Cursor. **ESC** zeigt die Befehle (S speichern, A abbrechen, Q zitieren, D Zeile löschen); direkt gehen Strg-Z, Strg-A, Strg-Q und Strg-Y sowie `/s` und `/a` auf eigener Zeile. Beim Antworten öffnet Strg-Q das Zitatfenster mit dem Original: Enter übernimmt die markierte Zeile, `A` alles, ESC schließt. Manche Programme (Browser-Terminal, Terminal mit Flusskontrolle) fangen Strg-Tasten ab, dann hilft ESC. Ohne ANSI oder mit `fse_enabled` = aus gilt der Zeileneditor.

## Bretterlisten im ANSI-Layout

Bretter-, Nachrichten- und Dateilisten stehen mit ANSI in einem Rahmen mit Rollbalken (ab 40 × 14 Zeichen und mit Lightbar). Pfeile, Bild auf/ab, Pos1/Ende und Zahl + Enter bewegen den Balken. Über dem Rahmen erscheint, falls vorhanden, ein Kopfbild: `screens/head_messages.ans` bzw. `head_files.ans`, im ANSI-Editor gestaltbar (entfällt in zu kleinen Fenstern). Die Rahmenfarben sind die Theme-Texte `list.frame` und `list.title`.

## POP3, FTP, FileFix und QWK-Netz

Alles ist ab Werk **aus**. Passwörter werden nur über TLS oder von diesem Rechner aus angenommen; für Zugriff von außen erst `python3 -m phosphor cert`, dann TLS einschalten.

- **POP3** (`pop3_port`, `pop3_host`, `pop3_tls`): private Post mit einem Mailprogramm abholen. Gelöscht wird erst beim sauberen Abmelden.
- **FTP** (`ftp_port`, `ftp_host`, `ftp_tls` = implizites FTPS, `ftp_pasv_min/max` für die Firewall): `/<bereich>/<datei>` laden und hochladen, `/qwk/ID.QWK` und `ID.REP`. Rechte, Tageslimit, Ratio, Virenscan und Freigabe gelten wie am Telefon. Nur passiver Modus, kein Löschen oder Umbenennen.
- **FileFix** (FidoNet-Hub mit TIC): Link in `config/ftn.json` bekommt `"filefix_password"` und `"filefix_allow": ["UTIL*"]`. Netmail an `FileFix`, Passwort im Betreff, `+BEREICH`, `-BEREICH`, `%LIST`, `%QUERY`, `%HELP`. Bestellen erlaubt nur den Empfang, nicht das Einsenden.
- **QWK-Netz, Hub:** FTP einschalten, je Knoten ein Konto anlegen und unter `qwk_net_accounts` eintragen. Seine Beiträge erscheinen als `Name@Konto`. Private Post läuft nicht über das Netz.
- **QWK-Netz, Knoten:** `config/qwknet.json`, dann BBS neu starten oder `python3 -m phosphor qwk-poll`. `areas` ordnet die Konferenznummer des Hubs (Nummer in dessen `CONTROL.DAT`) einem eigenen Bereichskürzel zu:

```json
{"hubs": [{"id": "HUBID", "host": "hub.example.org", "port": 2121, "tls": true, "verify": true,
           "user": "mynode", "password": "…", "poll_minutes": 60, "areas": {"1": "general"}}]}
```

`verify: false` nur bei selbstsigniertem Zertifikat (dann ist der Hub nicht überprüft). Beim ersten Abfragen werden nur neue eigene Beiträge verschickt, nicht das Archiv. Die Datei enthält ein Passwort im Klartext.

## DOS-Doors (DOSBox-X)

System → Doors → Art „DOS-Door“: Spielordner (wird Laufwerk C:), Startbefehl und bei Bedarf der Pfad zu DOSBox-X. DOSBox-X und die Spiele installierst du selbst. Die BBS stellt COM1 als virtuelles Modem bereit und schreibt `DOOR.SYS`, `DOOR32.SYS` und `DORINFO1.DEF` nach `C:\\NODE<n>` (Platzhalter `{drop}`, Leitung `{node}`).

- **Automatisch installieren:** System → Doors → „DOS-Spiel installieren“ nimmt ein ZIP oder einen Ordner, legt die Dateien unter `<instanz>/doors/` ab, rät Startprogramm und Einrichtungsprogramm und legt die Door an. „DOSBox zum Einrichten öffnen“ zeigt das Fenster auf diesem Rechner. Heruntergeladen wird nichts. Der Ordner `doors/` ist in der Sicherung.
- Viele Spiele brauchen einen FOSSIL-Treiber (BNU oder X00): in den Spielordner legen und vor dem Spiel im Startbefehl laden.
- Zum Einrichten „DOSBox-Fenster zeigen“ einschalten. „Nur ein Anrufer zur Zeit“ lässt man an, wenn das Spiel nicht mehrfach laufen kann.
- Geprüft mit DOSBox-X auf dem Mac (Text in beide Richtungen), noch nicht mit einem echten Door-Spiel und nicht unter Windows oder Linux.

## Wo die Dateien liegen

Jeder Dateibereich hat einen Ordner. Ohne eigenen Pfad ist das `<zentraler Ordner>/<kürzel>/`. Den zentralen Ordner stellst du mit `files_dir` ein (Oberfläche: Einstellungen → „Zentraler Dateiordner“), leer = `data/files/areas`. Schreibweise wie im System: `/Volumes/Platte/BBS`, `/srv/bbs/files`, `D:\\BBS\\Files` (direkt in `bbs.json` mit doppeltem Backslash). Beim Ändern bleiben vorhandene Dateien liegen; erst `python3 -m phosphor files-relocate --all` (Probelauf), dann mit `--apply`. Ein alter Ordner außerhalb der Instanz muss bis dahin in `file_roots` stehen. Ordner außerhalb von `data/files` fehlen in der Sicherung. Nachrichten liegen nicht in Ordnern, sondern in der Datenbank `data/bbs.db`.

## ANSI-Editor

In der Steuer-Oberfläche unter **ANSI-Editor** (oder bei Menüs → ANSI-Dateien → „Im ANSI-Editor“): eigene und eingebaute Bilder öffnen und bearbeiten. Werkzeuge: Stift, Halbblock-Pinsel, Linie, Rechteck, gefülltes Rechteck, Füllen, Text, Auswahl (⌘C/⌘X/⌘V, Pfeile verschieben, Entf), Pipette, Radierer; Rückgängig mit ⌘Z, Speichern mit ⌘S. 16 Vorder- und 8 Hintergrundfarben, CP437-Zeichen, 40 bis 160 Spalten, bis 200 Zeilen.

Gespeichert wird als Pipe-Text nach `themes/<Theme>/screens/`; eine Datei mit dem Namen eines eingebauten Bildes ersetzt dieses (löschen stellt das Original wieder her). „Als .ans exportieren“ schreibt eine klassische CP437-Datei mit SAUCE nach `<Instanz>/export/`. Nutzt ein Menü das Bild, lassen sich die Menüpunkte mit dem Werkzeug „Menüpunkt“ per Klick setzen. Ebenen gibt es nicht; Blinken und 24-Bit-Farben aus fremden Dateien gehen verloren.

## Themes anpassen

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
Platzhalter: `|UN` Handle, `|BN` BBS-Name, `|SY` Sysop, `|ND` Node, `|OL` online, `|UC` Mitglieder, `|DT` `|TM` Datum/Zeit, `|SL` Stufe.
Dateien sind UTF-8; sie werden je nach Terminal als UTF-8, CP437 oder ASCII ausgegeben.

## Tests

```bash
python3 -m unittest discover -s tests      # alles, nacheinander (rund 5 Minuten)
tools/test_all.sh                          # dasselbe über das Skript
tools/test_all.sh python3 /pfad/zu/venv/bin/python    # mehrere Python-Versionen gleichzeitig
tools/test_all.sh -f phase29               # nur Testdateien mit diesem Namensteil
```

`tools/test_all.sh` startet für jeden angegebenen Interpreter einen eigenen Lauf **parallel** (bei zwei Interpretern etwa die halbe Wartezeit), schreibt je Lauf ein Log in einen Temp-Ordner und gibt am Ende Zusammenfassung und Exit-Code aus (0 = alles bestanden). Mit `LRZSZ_DIR=/ordner/mit/lsz` laufen auch die Zmodem-Tests. Wackelt bei gleichzeitigen Läufen ein zeitkritischer Test, wiederholt das Skript die durchgefallenen Tests einmal allein und meldet das ausdrücklich; nur was auch dann durchfällt, zählt als Fehler.

## Dateien und Zmodem

Dateibereiche gibt es ab Phase 3 (`F` im Hauptmenü): Liste, Beschreibung, Suche, „Neue Dateien“, Textvorschau,
Download (mehrere Dateien auf einmal, z. B. `1,3-5`) und Upload.

**Download-Warteschlange, Master-Liste, ZIP-Inhalt** (Dateimenü `F`):

- **Warteschlange:** In jeder Dateiliste legt `A` Dateien (Nummern wie bei `D`, z. B. `1,3-5`) in die Warteschlange, auch aus verschiedenen Bereichen. Im Dateimenü zeigt `B` sie, dort laden `D` alle auf einmal (ein Protokoll, ein Übertragungsstart), `R` entfernt Einträge, `C` leert sie. Höchstens 50 Dateien, die Warteschlange gilt für den laufenden Anruf. Beim Laden gelten wie immer Download-Stufe, Zugriffsausdruck, Tageslimit und Ratio. Dateien, die inzwischen gelöscht oder unsichtbar sind, fliegen vorher raus. Nur tatsächlich gesendete Dateien verlassen die Warteschlange.
- **Master-Liste** (`M`): alle Dateien aus allen Bereichen, die der Benutzer sehen darf (Stufe, Gruppen, Ausdruck, Ordner), mit Sortierung nach Name, Größe, Beliebtheit, Bereich oder neueste zuerst. Höchstens die letzten 2000 Dateien. Aus der Liste kann man wie gewohnt ansehen, laden und in die Warteschlange legen.
- **ZIP-Inhalt** (`Z` in der Dateiliste): zeigt Namen, Größen und Datum der Einträge, ohne etwas zu entpacken. Namen aus dem Archiv werden bereinigt, damit sie das Terminal nicht verstellen. Es werden höchstens 2000 Einträge gezeigt.

**Sysop-Dateiwerkzeuge:**

- **Mass-Import** (Sysop-Menü `S` → `J`, oder `python3 -m phosphor import-files --dir instance [--area kürzel]`): Dateien, die du in `instance/import/` ablegst, werden in die Dateibereiche übernommen. Ein Unterordner mit dem Kürzel eines Bereichs (`import/games/doom.zip`) bestimmt den Bereich, lose Dateien gehen in den Bereich, den du beim Aufruf wählst (Kommandozeile: `--area`, ohne Angabe werden sie übersprungen). Eine Beiwerk-Datei `doom.zip.desc` liefert die Beschreibung (sonst `FILE_ID.DIZ` aus dem ZIP). Wie bei Uploads gelten `file_max_mb`, Duplikate (SHA-256), ZIP-Prüfung und `scan_command`. Übernommene Dateien verlassen den Ordner, übersprungene bleiben mit Grund in der Meldung liegen. Es wird nur aus diesem festen Ordner gelesen, Symlinks und versteckte Dateien werden ignoriert, höchstens 500 Dateien pro Lauf. Importierte Dateien gelten sofort als freigegeben und bringen kein Upload-Guthaben.
- **Ändern und Verschieben** (in jeder Dateiliste, ab Stufe 200): `E` ändert Name und Beschreibung (Enter = behalten, `-` leert die Beschreibung), `M` verschiebt Dateien in einen anderen Bereich. Alles steht im Audit-Log.

| Protokoll | Voraussetzung |
|---|---|
| **Ymodem-Batch**, **Xmodem-1K**, **Xmodem-CRC** | eingebaut, läuft überall |
| **Zmodem** | Programm `sz`/`rz` aus *lrzsz* muss auf dem Server installiert sein (`brew install lrzsz`, `apt install lrzsz`; im Docker-Image enthalten) |

Der Client muss Binärübertragung über Telnet unterstützen (SyncTERM, NetRunner, Tera Term u. a. tun das).
Uploads normaler Benutzer werden **erst nach Freigabe** durch den Sysop sichtbar (Sysop-Menü → „Uploads freigeben“;
abschaltbar mit `upload_approval: false`). Geprüft werden: Größe (`file_max_mb`), Duplikate (SHA-256),
ZIP-Integrität, `FILE_ID.DIZ` als Beschreibungsvorschlag und optional ein Virenscanner
(`scan_command`, z. B. `clamscan --no-summary {file}`; schlägt der Befehl fehl, wird die Datei abgelehnt).

## Wo die Dateien auf der Festplatte liegen

Jeder Dateibereich hat einen Ordner; neue Dateien (Upload, Import, TIC) liegen dort unter ihrem Originalnamen. Standard ist `instance/data/files/areas/<kürzel>/`. Einen eigenen Ordner setzt du in der GUI (Bereiche → Bereich → „Ordner auf der Festplatte“) oder im Sysop-Menü (`F` → Bereich → `P`). Er muss unterhalb von `data/files` liegen oder unterhalb eines Ordners aus `file_roots` (Einstellungen → „Weitere erlaubte Ordner“, z. B. `/Volumes/BBS-Platte`; wirkt nach einem Neustart der BBS). Zwei Bereiche können nicht denselben Ordner benutzen. Gibt es den Namen im Ordner schon (Groß/Klein egal), wird die neue Datei zu `name (2).ext`; überschrieben wird nie.

**Vorhandene Dateien** (`data/files/<Nummer>`) bleiben, wie sie sind, und funktionieren weiter. Umziehen nur auf Befehl, erst als Probelauf:

```bash
python3 -m phosphor files-relocate --dir instance
```

```bash
python3 -m phosphor files-relocate --dir instance --apply
```

`--apply` sichert vorher die Datenbank und schreibt ein Protokoll nach `data/backups/umzug-*.jsonl`; `--undo <Protokoll>` legt alles zurück. `--all` zieht auch schon einsortierte Dateien nach, wenn du den Ordner eines Bereichs geändert hast. `python3 -m phosphor files-check --dir instance` (läuft auch beim nächtlichen Aufräumen) markiert fehlende Dateien als `[offline]`, ohne etwas zu löschen. **Sicherung:** Ordner außerhalb von `data/files` sind nicht in der Sicherung enthalten; die musst du selbst sichern.

### Mass-Upload: Dateien direkt in die Bereichsordner kopieren

Kopiere die Dateien in den Ordner eines Bereichs und lies sie ein: GUI (Bereiche → „Neue Dateien einlesen“), Sysop-Menü `S` → `E`, Zeitplan (Einstellungen → „Mass-Upload täglich um“) oder Kommandozeile, erst als Probelauf:

```bash
python3 -m phosphor mass-upload --dir instance --dry-run
```

```bash
python3 -m phosphor mass-upload --dir instance
```

Die Dateien bleiben, wo sie sind. Nur Namen mit unerlaubten Zeichen (auch Umlaute) oder über 80 Zeichen werden angepasst, die Endung bleibt. Doppelte Inhalte, leere Dateien, defekte ZIPs und Scanner-Funde werden nicht eingetragen und bleiben liegen. Die Größengrenze für Uploads gilt hier nicht. Der Zeitplan überspringt Dateien, die in den letzten zwei Minuten geändert wurden. Einstellbar: Uploader-Name, Text bei fehlender Beschreibung, Ignorierliste.

**Beschreibungen** (auch bei Upload und `import/`), der erste Treffer gewinnt: `<name>.desc`, `FILE_ID.DIZ` im ZIP, `DESC.SDI` im ZIP, `DESCRIPT.ION` im Ordner, Indexdatei (`FILES.BBS`), ZIP-Kommentar. Reihenfolge unter Einstellungen änderbar. Bis 4 Zeilen à 60 Zeichen.

**Indexdateien:** Liegt `FILES.BBS` (Name einstellbar, z. B. auch `00index.txt`) im Ordner, liefert sie die Beschreibungen; sie selbst wird nicht als Datei eingetragen. Format `auto` überspringt Größe und Datum hinter dem Namen und setzt eingerückte Zeilen (auch mit `|`) fort; feste Vorlagen `inline`, `pcboard`, `gtpower` und `custom` sind einstellbar. Der Probelauf zeigt, was ankommt. Optional: Beschreibungen schon eingetragener Dateien aus der Liste aktualisieren, und eine vollständig eingelesene Liste nach `data/backups/` wegräumen (beides standardmäßig aus).

### Archive lesen und entpacken

ZIP und TAR (auch `.tar.gz`, `.tar.bz2`, `.tar.xz`) gehen ohne Zusatzprogramm. RAR, 7z, ARJ, LZH und ZOO brauchen das jeweilige Programm (`unrar`, `7z`, `arj`, `lha`, `zoo`); die Befehle stehen unter Einstellungen → „Externe Entpacker“. In der Dateiliste zeigt `Z` den Inhalt, der Sysop entpackt mit `X` in einen Dateibereich. Auf der Kommandozeile:

```bash
python3 -m phosphor unpack paket.zip --area kuerzel --dir instance
```

Das Archiv bleibt erhalten. Ordner im Archiv werden nicht übernommen (Bereiche sind flach), gleiche Namen bekommen `(2)`, und wie beim Import gelten Duplikatprüfung und Virenscan. Entpackt wird in einen temporären Ordner mit Grenzen für Größe, Anzahl und Größenverhältnis (Zip-Bombe); Pfade, die hinausführen, brechen ab, Links werden verworfen, aus dem Archiv wird nichts ausgeführt. Bei externen Programmen kann die BBS Pfade erst nach dem Entpacken prüfen: benutze aktuelle Versionen. Einzelne Dateien aus einem Archiv herunterladen geht noch nicht.

## Administration (Sysop, Stufe 200+)

Im Hauptmenü `S` → Sysop-Werkzeuge. Alles in der laufenden BBS, ohne Dateien zu editieren:

| Taste | Funktion |
|---|---|
| `U` | **Benutzerverwaltung**: Stufe ändern, sperren/entsperren (trennt sofort), Passwort zurücksetzen, Zeit- und Download-Limit pro Benutzer, „Löschen“ (Konto wird anonymisiert, Beiträge bleiben) |
| `M` / `F` | **Nachrichten- und Dateibereiche**: anlegen, umbenennen, Lese-/Schreib-/Download-/Uploadstufen, leere Bereiche löschen |
| `P` | Uploads freigeben |
| `N` | **Nodes**: wer ist wo, Benutzer trennen, Durchsage an alle (erscheint im nächsten Menü) |
| `C` | **Einstellungen** live ändern und speichern (Host, Port und externe Befehle bewusst nur per Datei) |
| `T` | **Statistik**: Laufzeit, Benutzer, Anrufe pro Tag, Nachrichten, Dateien, Datenbankgröße |
| `L` | **Logs** ansehen (BBS-Log und Audit-Log) |
| `B` | **Sicherung und Wartung** sofort ausführen |

Jede Verwaltungsaktion landet im Audit-Log `data/logs/audit.log`.

### Limits

`daily_minutes` (Standard 120), `daily_download_mb` und `daily_messages` (Standard unbegrenzt) gelten pro Benutzer und Tag;
pro Benutzer lassen sie sich überschreiben (`0` = unbegrenzt). Sysops (Stufe 200+) sind ausgenommen. Fünf Minuten vor Ablauf gibt es eine Warnung.
Die Zeit wird beim Auflegen verbucht und am nächsten Menü geprüft; in einem langen Editor-Vorgang endet der Anruf erst, wenn der Benutzer ins Menü zurückkehrt.

### Terminal und Theme

**Erkennung:** Nach der Sprachwahl fragt die BBS das Terminal selbst nach ANSI und Zeichensatz (UTF-8 oder CP437). Antwortet es nicht oder unklar, erscheint wie bisher die Auswahl; dort gibt es auch „ASCII“. Abschalten: `detect_terminal`.

**Theme:** Anrufer wechseln im Profil mit `D` zwischen den Themes aus `themes` (Standard `default`); das Theme aus `theme` ist immer dabei, die Wahl wird im Konto gespeichert. Mit `ask_theme` fragt die BBS zusätzlich schon beim Verbinden; ein gespeichertes Theme gilt nach der Anmeldung. Eigene `menus.json` brauchen den Punkt `set_theme`.

### Suche nach neuen Nachrichten

Im Nachrichtenmenü: `N` liest alles Neue Bereich für Bereich, `K` zeigt eine Kurzübersicht (Nummer lesen, `M` alles als gelesen markieren), `B` wählt, welche Bereiche durchsucht werden. Neu angelegte Bereiche sind automatisch dabei. Eigene `menus.json` im Instanz-Theme brauchen die Punkte `msg_quickscan` und `msg_scan_areas`.

### Absender ignorieren und Rundmail

**Ignorieren:** Profil → `X`. Nachrichten und Post dieses Namens werden dem Benutzer nicht mehr gezeigt und nicht mitgezählt (auch in QWK und POP3). Sich selbst und Sysops kann man nicht ignorieren. NNTP und QWK-Netz bleiben ungefiltert.

**Rundmail:** Im Postfach sieht der Sysop `A` (an alle, wahlweise ab einer Stufe). Gesperrte Konten und Systemkonten bekommen nichts.

### Top-Listen und Dateiliste

**Top-Listen** (Hauptmenü `T`): die meisten Anrufe, Nachrichten, Uploads und die am häufigsten geladenen Dateien, nur aus Bereichen, die der Anrufer sehen darf. **Dateiliste** (Dateimenü `L`): `FILES.TXT` (CP437) mit allen sichtbaren Dateien und Beschreibungen zum Herunterladen; zählt nicht als Download. Eigene `menus.json` brauchen die Punkte `toplists` und `file_list_get`.

### Chat-Zeiten und Pflicht-Umfragen

`page_hours` (z. B. `18:00-23:00`, auch über Mitternacht) begrenzt den Sysop-Ruf `/page` im Chat; der Sysop selbst ist ausgenommen. Eine Umfrage wird im Sysop-Menü der Umfragen mit `P` + Nummer zur Pflicht: nach der Anmeldung muss abgestimmt werden, bevor es weitergeht (nur im BBS-Menü, noch nicht in der Steuer-Oberfläche).

### Sicherung und Wartung

Täglich automatisch (`backup_time` 03:30, `cleanup_time` 04:00, leer = aus): Die Sicherung ist ein konsistenter Schnappschuss der Datenbank
plus `config/`, `themes/`, `doors/` (ganze Door-Ordner samt Spielständen) und optional `data/files/` als `data/backups/phosphor-*.tar.gz` (die letzten `backup_keep` bleiben).
Die Wartung entfernt alte Anrufprotokolle (`keep_calls_days`), alte Temp-Dateien und verwaiste Upload-Dateien.

### Bereinigung, Konto-Ablauf und IP-Listen

**Bereinigung** (täglich um `purge_time`, Standard 04:30, leer = aus; sofort mit `python3 -m phosphor purge`, im Sysop-Menü `S` → `B` → `P` oder in der GUI unter „Werkzeuge“):
- **Nachrichten:** Pro Bereich lassen sich Höchstzahl und Höchstalter festlegen (Sysop-Menü, Bereich bearbeiten: `M` und `E`, oder in der GUI). Der Wert 0 nimmt den Standard `msg_max_messages` / `msg_max_age_days`, und 0 ist dort unbegrenzt. Es bleiben immer die neuesten Nachrichten. Als gelöscht markierte Nachrichten verschwinden nach 7 Tagen. Nachrichten, die noch nicht an FidoNet gesendet wurden, bleiben immer.
- **Inaktive Konten:** Mit `purge_inactive_days` > 0 werden Konten ohne Anruf in dieser Zeit gelöscht (anonymisiert wie beim Löschen durch den Sysop, Beiträge bleiben). Nur Stufen unter `purge_inactive_below_level` (Standard 100) und nie Sysops, Systemkonten oder gerade angemeldete Benutzer.
- **Ablauf:** Ein Konto kann am Stichtag ablaufen (Sysop-Menü Benutzer bearbeiten: `V`, oder GUI). Dann sinkt die Stufe auf `expire_to` (Standard 1) und der Ablauf wird gelöscht. Es greift beim nächsten Anruf, bei der Bereinigung und bei laufenden Anrufern innerhalb weniger Sekunden. Mit `new_user_expire_days` > 0 bekommen neue Konten automatisch eine Probezeit (danach `new_user_expire_to`).

**IP-Listen** (`config/ip_blacklist.txt` und `config/ip_whitelist.txt`, eine Adresse oder ein Netz pro Zeile, `#` beginnt einen Kommentar; IPv4 und IPv6, CIDR wie `198.51.100.0/24`):
- Die **Blacklist** weist die Verbindung bei Telnet, TLS, SSH, Web, NNTP, SMTP und BinkP sofort ab.
- Die **Whitelist** gewinnt gegen die Blacklist und befreit außerdem von der automatischen Sperre und der Grenze `max_per_ip`. Trage dort deine eigenen Adressen ein.
- Bearbeiten im Sysop-Menü (`S` → `I`: Eintrag hinzufügen und entfernen, verbundene Anrufer der gesperrten Adresse werden getrennt), in der GUI unter „Werkzeuge“ oder direkt in den Dateien. Die BBS liest sie alle paar Sekunden neu und überspringt ungültige Zeilen mit einer Warnung im Log.
- Ländersperren gibt es nicht, dafür bräuchte man Geodaten. Eine Länderliste aus CIDR-Netzen kannst du in die Blacklist kopieren, sie verträgt etliche Zehntausend Zeilen.

```bash
python3 -m phosphor backup                          # Sicherung jetzt (BBS darf laufen)
python3 -m phosphor restore instance/data/backups/phosphor-DATUM.tar.gz   # BBS vorher stoppen!
python3 -m phosphor passwd Sysop                    # Passwort zurücksetzen, wenn man ausgesperrt ist
```

Beim Zurückspielen wird jeder gesicherte Door-Ordner komplett ersetzt, später installierte Doors bleiben. Doors außerhalb von `<instanz>/doors` werden nicht gesichert. Läuft bei der Sicherung gerade ein `single`-Door, steht eine Warnung im Protokoll, weil der Spielstand unvollständig sein kann.

Die Wiederherstellung prüft das Archiv (keine fremden Pfade, keine Links) und behält die alte Datenbank als `bbs.db.before-restore`.

## Verschlüsselung: TLS und SSH

Telnet ist unverschlüsselt. Für Betrieb im Internet gibt es zwei verschlüsselte Zugänge, beide in `config/bbs.json` einzuschalten (Standard: aus):

**Telnet über TLS** (für SyncTERM, NetRunner u. a.; kein Zusatzpaket nötig, braucht `openssl` nur zum Erzeugen des Zertifikats):

```bash
python3 -m phosphor cert --host meine-bbs.example.org
```

Danach `"tls_port": 2325` setzen und neu starten. Das Zertifikat ist selbstsigniert; wer ein echtes (z. B. Let's Encrypt) hat, trägt die Pfade in `tls_cert` und `tls_key` ein.

**SSH** (für jeden normalen SSH-Client; braucht `pip install asyncssh`, im Docker-Image enthalten):

```bash
pip install "asyncssh>=2.14"
```

Dann `"ssh_port": 2222` setzen. Anmeldung mit BBS-Benutzername und Passwort: `ssh -p 2222 Sysop@localhost`. Der Benutzername `new` führt ohne Passwort zur Registrierung. Es gibt nur Terminal-Sitzungen, keine Befehle, kein Port-Forwarding und kein SFTP. Der Hostschlüssel wird beim ersten Start erzeugt (`config/ssh_host_key`). Fehlversuche zählen für die IP-Sperre mit. Dateiübertragungen (Ymodem/Xmodem) laufen auch über SSH.

Wer von außen erreichbar ist, sollte den Telnet-Port nur im lokalen Netz lassen.

## Plugins

Ein Plugin ist eine Python-Datei in `plugins/` der Instanz mit einer Funktion `setup(api)`. Aktiviert wird es in `config/bbs.json`:

```json
"plugins_enabled": ["hello", "quote"],
"plugins": {"quote": {"extra": ["Mein eigener Spruch"]}}
```

Mitgeliefert sind `hello` (Beispiel mit Zähler) und `quote` (Zitat des Tages). Ein eigenes Plugin:

```python
def setup(api):
    api.strings("de", {"my.title": "Mein Plugin"})
    @api.action("hi")                       # wird zu "<dateiname>.hi"
    async def hi(s, arg):
        await s.term.send("Hallo |UN!\n")
        await s.pause()
    api.menu_item("main", "X", "my.title", "meinplugin.hi")
    @api.on("login")
    def on_login(session):
        api.set("letzter", session.user["handle"])   # eigener Speicher (JSON)
```

Ereignisse: `startup`, `shutdown`, `login`, `logout`, `user_registered`, `message_posted`, `mail_sent`, `file_uploaded`, `oneliner_added`. Fehler in einem Plugin beenden weder den Anruf noch andere Plugins, sie landen im Log. Im Sysop-Menü zeigt `[X] Plugins`, was geladen ist und was nicht. **Plugins laufen mit allen Rechten des BBS-Prozesses – nur Code aus vertrauenswürdiger Quelle aktivieren.** Die vollständige Beschreibung steht im Kopf von [phosphor/plugins.py](phosphor/plugins.py).

## Chat

Hauptmenü `[C]`: Chaträume im Speicher, kein Verlauf. Befehle: `/who`, `/rooms`, `/join <raum>`, `/me <text>`, `/msg <benutzer> <text>` (privat), `/page` (ruft online befindliche Sysops, höchstens alle 2 Minuten), `/quit`. Sysops können mit `/kick <benutzer>` jemanden in den Raum `main` zurückschicken. Eingehende Zeilen zerstören die halbfertige Eingabe nicht; Flood-Schutz und Längenbegrenzung sind eingebaut, Pipe-Codes im Text färben nichts um.

## Doors

Hauptmenü `[G]`. Doors stehen in `config/doors.json` (beim `init` wird ein Beispiel angelegt):

```json
[{"key": "G", "name": "Zahlenraten", "level": 10, "max_minutes": 15,
  "command": ["{python}", "-m", "phosphor.doors_examples.guess"]}]
```

- `command` ist eine Argumentliste, keine Shell. Platzhalter: `{python}` `{node}` `{handle}` `{dir}` `{dropfile}` `{door32}`.
- Pro Start gibt es einen eigenen Ordner mit **DOOR.SYS**, **DOOR32.SYS** und **DOOR.JSON** (Benutzer, Node, Restzeit, Sprache, Terminal); er wird danach gelöscht.
- `"pty": true` (nur macOS/Linux) startet das Programm an einem Pseudo-Terminal, nötig für curses-Programme. Ohne `pty` laufen Pipes überall; dann schreibt das BBS die Eingabe mit (`"echo": false` schaltet das ab) und wandelt Enter in LF um.
- `"encoding": "cp437"` für klassische ANSI-Doors; die Ausgabe wird auf den Zeichensatz des Anrufers umgesetzt.
- Das Programm bekommt nur eine minimale Umgebung (PATH, TERM, LANG, `PHOSPHOR_*`), nicht die Variablen des BBS. Es endet, wenn der Anrufer auflegt oder die Zeit abläuft. Native DOS-Doors brauchen einen Emulator (DOSBox) in `command`; das ist nicht mitgeliefert.
- **Doors laufen mit den Rechten des BBS-Prozesses** – nur Programme aus vertrauenswürdiger Quelle eintragen.

## Web-Terminal und Web-Dashboard

Aktivieren mit `"web_port": 8080` in `config/bbs.json` (Standard: aus). Gebunden wird an `web_host` (Standard `127.0.0.1`).

- `http://localhost:8080/` – Terminal im Browser. Der ANSI-Emulator ist selbst geschrieben (keine Fremdbibliothek, kein CDN), Farben, Lightbar, Chat und Doors funktionieren; die Schrift skaliert auf die Fensterbreite.
- `http://localhost:8080/admin` – Dashboard für Sysops (Stufe 200+, Anmeldung mit BBS-Konto): Statistik, Nodes mit „Kick“, Durchsage, Plugins, Benutzer sperren/entsperren. Alle Aktionen landen im Audit-Log.
- Für den Zugriff von außen **einen Reverse-Proxy mit TLS davorsetzen** (der WebSocket-Pfad ist `/ws`) oder `"web_tls": true` mit Zertifikat (`python3 -m phosphor cert`) und `web_host` anpassen. Das Dashboard verweigert Anmeldungen über unverschlüsselte Verbindungen von anderen Rechnern. Schreibende Aufrufe verlangen JSON und denselben Ursprung (gegen CSRF), der WebSocket prüft den Ursprung ebenfalls.
- Hinter einem Reverse-Proxy sehen alle Besucher die Adresse des Proxys; die Grenzen „Verbindungen pro IP“ und die IP-Sperre gelten dann gemeinsam.

## Offline-Mail (QWK)

Im Nachrichtenmenü (`[M]`): `[D]` lädt ein Paket `PHOSPHOR.QWK` (die BBS-ID steht in `qwk_id`, sonst wird sie aus dem Namen gebildet), `[U]` nimmt die Antwortdatei `.REP` entgegen, `[S]` wählt die Bereiche. Das Paket enthält alle ungelesenen Nachrichten der gewählten Bereiche (Konferenz = Bereichsnummer) und die ungelesene private Post (Konferenz 0), höchstens `qwk_max_messages`. Erst nach erfolgreichem Download gelten sie als gelesen.

- Funktioniert mit gängigen QWK-Readern (Klassisches Format: 128-Byte-Blöcke, Betreff höchstens 25 Zeichen).
- Absender einer hochgeladenen Antwort ist immer der angemeldete Benutzer. Schreibrechte, Tageslimit und Größe werden geprüft; ungültige oder zu große `.REP`-Dateien (auch Zip-Bomben) werden abgelehnt.
- Übertragen wird mit den normalen Protokollen (Ymodem, Xmodem, Zmodem). Nicht getestet mit echten Readern wie MultiMail oder SlyMail.

## FidoNet (FTN)

Standardmäßig ist das BBS ein **Endknoten (Leaf)**: Es tauscht Echomail und Netmail mit einem oder mehreren Uplinks aus und leitet nichts für andere Knoten weiter (Hub-Betrieb: siehe unten). Eingeschaltet wird es mit `config/ftn.json`:

```json
{
  "enabled": true,
  "address": "2:240/9999",
  "origin": "Meine Box",
  "binkp_port": 24554,
  "links": [
    {"name": "Hub", "address": "2:240/1", "host": "hub.example.org", "port": 24554,
     "password": "sitzungspasswort", "packet_password": "paketpw", "areas": ["FSX_GEN"],
     "poll_minutes": 60, "netmail": true}
  ],
  "areas": {"FSX_GEN": {"area": "fsx_gen", "name": "FSX General"}}
}
```

- `areas` verknüpft einen Echotag mit einem lokalen Nachrichtenbereich (wird beim Start angelegt). Ein Link bekommt nur die Echos aus seiner Liste `areas`.
- **Empfang (Tosser):** Pakete (Typ 2+) und ZIP-Bündel in `data/ftn/inbound`. Nur Pakete bekannter Links mit richtigem Paketpasswort werden angenommen; Dubletten (MSGID), Schleifen (eigener PATH-Eintrag) und unbekannte Echos werden aussortiert, Kaputtes landet in `data/ftn/bad`. Netmail an uns kommt in die private Post des Benutzers (unbekannter Empfänger: zum Sysop), Netmail für andere Knoten wird nicht weitergeleitet.
- **Senden (Scanner):** Neue Beiträge in verknüpften Bereichen und Netmail (Nachrichtenmenü `[T]`) werden zu Paketen in `data/ftn/outbound/<link>/`, mit MSGID, REPLY, CHRS, SEEN-BY, PATH, Tearline und Origin. Importierte Nachrichten werden nie zurückgeschickt.
- **BinkP:** Das BBS ruft Links mit `host` im Takt von `poll_minutes` an und nimmt mit `binkp_port` Anrufe entgegen (CRAM-MD5 oder Klartext-Passwort, Dateien in beide Richtungen, Bestätigung per M_GOT). Abgebrochene Empfänge werden fortgesetzt; keine Kompression.
- Im Sysop-Menü zeigt `[W]` Links, Warteschlange und letzten Anruf; dort lassen sich Anrufen, Tossen und Scannen von Hand starten.
- **Wichtig:** Die Zusammenarbeit zweier eigener BBS-Instanzen ist getestet. Mit echten FidoNet-Mailern (binkd, Mystic, Synchronet) und einem echten Netz ist es **nicht getestet**. Für ein echtes Netz bitte zuerst mit dem Koordinator abstimmen (Knotennummer, Echo-Regeln) und mit einem Test-Echo anfangen. Das Passwort steht im Klartext in `ftn.json`; die Datei nur für den BBS-Benutzer lesbar machen.

### Hub-Betrieb

Mit `"hub": true` in `ftn.json` wird aus dem Endknoten ein Hub für eigene Downlinks:

```json
{
  "hub": true, "max_hops": 20,
  "links": [
    {"name": "Uplink", "address": "2:240/1", "host": "hub.example.org", "password": "...", "areas": ["FSX_GEN"],
     "netmail": true, "default_route": true},
    {"name": "Downlink", "address": "2:240/10", "password": "...", "packet_password": "...", "areas": ["FSX_GEN"],
     "netmail": true, "route": ["2:250/*"], "areafix_password": "geheim", "areafix_allow": ["FSX_*"]}
  ]
}
```

- **Echomail:** Was von einem Link kommt, wird lokal gespeichert und an alle anderen Abonnenten des Echos weitergegeben. Ein Link bekommt eine Nachricht nicht, wenn er schon in SEEN-BY oder PATH steht oder sie von ihm stammt. SEEN-BY (alle Abonnenten) und PATH (wir) werden ergänzt; Schleifen und Dubletten werden verworfen. Der Echo muss in `areas` stehen (wird lokal gespeichert), und der Absender muss ihn abonniert haben.
- **Netmail-Routing:** Netmail für andere Knoten geht an den Link mit genau dieser Adresse, sonst an den mit dem längsten passenden `route`-Muster (`*` und `?` erlaubt), sonst an den Link mit `default_route`. Nur Links mit `"netmail": true` dürfen Netmail einliefern oder bekommen. Sie geht nie zurück an den Absender, und mehr als `max_hops` Via-Zeilen werden verworfen. Netmail der eigenen Benutzer folgt denselben Routen.
- **AreaFix:** Netmail an `AreaFix` (oder `AreaMgr`) an unsere Adresse, Betreff = `areafix_password` des Links. Zeilen im Text: `+ECHO` oder `ECHO` abonniert, `-ECHO` bestellt ab, `%LIST` zeigt verfügbare Echos, `%QUERY` die eigenen Abos, `%HELP` die Hilfe. Abonnieren geht nur für Echos aus `areas`, die zu einem Muster in `areafix_allow` passen (leer = nichts). Ohne `areafix_password` ist AreaFix für den Link aus. Die Antwort kommt als Netmail. Die Abos stehen in `data/ftn/subscriptions.json` und überschreiben die Liste aus `ftn.json`.
- **Nicht dabei:** Zonengate-Logik, Weiterleitung nicht lokal gespeicherter Echos. Das Datum weitergeleiteter Nachrichten wird nicht erhalten, sondern neu gesetzt.
- Auch der Hub-Betrieb ist nur zwischen eigenen BBS-Instanzen getestet (Leaf → Hub → Leaf über echtes BinkP), nicht mit echten Fido-Mailern.

### Nodelist

Die FidoNet-Nodelist (Format FTS-5000) liegt als Datei in `data/ftn/nodelist/`: Textdatei oder ZIP, Name wie `nodelist.003`, `NODELIST.Z03` oder `nodelist.zip`. Es gilt die neueste Datei, die zu `"nodelist"` passt (Standard `nodelist.*`). Sie wird beim Start geladen und danach alle 30 Sekunden auf Änderungen geprüft; ist die neue Datei kaputt, bleibt die alte aktiv. Sysop-Menü `[W]` → `[N]` lädt sie sofort neu und zeigt Datei, Knotenzahl und CRC-Status.
- **Suche für Benutzer:** Nachrichtenmenü `[L]`. Gesucht wird nach Adresse (auch Teile wie `240/10` oder `2:240/*`), BBS-Name, Sysop oder Ort.
- **Netmail-Prüfung:** Beim Schreiben von Netmail (`[T]`) zeigt das BBS Name und Sysop des Ziels. Ist der Knoten down oder hold oder steht er nicht in der Liste, wird nachgefragt. Mit `"nodelist_strict": true` sind unbekannte Knoten verboten. Bei Punkt-Adressen zählt der Boss-Knoten.
- **Routing (Hub):** Gibt es weder einen direkten Link noch ein `route`-Muster, geht Netmail an den Link, der der Hub oder der Host des Ziels laut Nodelist ist, erst dann an die Standardroute.
- **Verbindungsdaten:** Ein Link ohne `host` mit `"use_nodelist": true` holt Adresse und Port aus den Flags `IBN`/`INA` des Knotens. Ein eingetragener `host` hat Vorrang. Knoten mit down/hold oder ohne IBN werden nicht angerufen; Hostnamen aus der Liste werden auf erlaubte Zeichen geprüft.
- **Eingang:** Mit `"nodelist_accept_inbound": true` übernimmt das BBS eine per BinkP gelieferte Datei namens `NODELIST.nnn`, `NODELIST.Znn` oder `NODELIST.ZIP`, aber nur, wenn die CRC der Kopfzeile stimmt. Dateien ohne oder mit falscher CRC landen in `data/ftn/bad`. Es bleiben die letzten vier Listen erhalten.
- **Nodediffs:** Statt der ganzen Liste kannst du die wöchentliche Änderungsdatei (`NODEDIFF.nnn`, `NODEDIFF.Znn`, auch als ZIP) verwenden. Sie wird auf die neueste Liste im Ordner angewendet; das Ergebnis heißt wieder `nodelist.<Tag>`. Übernommen wird sie nur, wenn die CRC der **neuen** Liste in deren Kopfzeile stimmt. Eine falsche Basisliste, ein Übertragungsfehler oder Manipulation fallen dadurch auf, dann bleibt alles unverändert. Zwei Wege:
  - automatisch per BinkP, mit `"nodelist_accept_inbound": true` (wie bei ganzen Listen; abgelehnte Dateien landen in `data/ftn/bad`)
  - von Hand: `python3 -m phosphor nodediff NODEDIFF.010` (das laufende BBS lädt die neue Liste innerhalb von 30 Sekunden)
  Es bleiben die letzten vier Listen. Die Diff muss die ganze Basisliste abdecken (Befehle `C`, `D`, `A`), sonst wird sie abgelehnt. Die CRC der Diff selbst wird nicht verlangt, weil allein die CRC der neuen Liste zählt.
- **Nicht dabei:** Pointlisten, ARC/ARJ-Archive und automatisches Abholen per FREQ/TIC. Der Nodediff-Code ist nur gegen selbst erzeugte Dateien getestet, nicht gegen eine echte FidoNet-Nodediff. Die CRC-Prüfung folgt der üblichen CRC-16-Variante, ist aber nur gegen selbst erzeugte Listen getestet, nicht gegen eine echte Nodelist. Bei einer echten Liste bitte zuerst im Sysop-Menü den CRC-Status ansehen, bevor du `nodelist_accept_inbound` einschaltest.

### Zugriffs-Ausdrücke (ACS)

Neben Stufe und Gruppen kann jeder Zugriff an einen kurzen Ausdruck gebunden werden. Ein leerer Ausdruck erlaubt alle.

| Begriff | Bedeutung |
|---|---|
| `s20` | Stufe mindestens 20 |
| `g:vips` | Mitglied der Gruppe `vips` |
| `u:alice` | genau dieser Benutzer |
| `c5` / `a30` / `p3` | mindestens 5 Anrufe / Konto 30 Tage alt / 3 freigegebene Uploads |
| `h8-18` / `w1-5` | Uhrzeit (Stunde) / Wochentag (1=Mo bis 7=So), auch über Mitternacht (`h22-6`) |
| `l:de` | Sprache des Benutzers |

Verknüpfung: Leerzeichen oder `&` = UND, `|` = ODER, `!` = NICHT, Klammern gruppieren; UND bindet stärker als ODER. Beispiele: `s10 g:vips`, `g:vips | s100`, `!g:banned s10`, `(h8-18 w1-5) | s200`.
- **Wo:** Nachrichtenbereiche (lesen, schreiben), Dateibereiche (sehen, Download, Upload), Menüpunkte (`"acs"` in `menus.json`) und Doors (`"acs"` in `doors.json`). Die ACS gilt zusätzlich zu Stufe und Gruppen, auch bei QWK und NNTP. Sysop-Menü, Bereich bearbeiten: `[A]` ACS lesen, `[P]` schreiben (Nachrichten), `[W]` Download und `[U]` Upload (Dateien); `-` entfernt den Ausdruck.
- **Prüfwerkzeug:** Sysop-Menü `[A]` zeigt, was ein Ausdruck bedeutet und welche Benutzer ihn gerade erfüllen. Falsche Ausdrücke werden beim Speichern mit Fehlerposition abgelehnt.
- **Sicherheit:** Es wird nie Code ausgeführt, der Ausdruck wird nur gelesen und ausgewertet (Länge und Verschachtelung sind begrenzt). Ein ungültiger gespeicherter Ausdruck erlaubt niemanden außer Sysops (Stufe 200+), die ACS immer umgehen, damit sie sich nicht aussperren. Das Prüfwerkzeug zeigt deshalb auch Sysops nur, wenn sie den Ausdruck wirklich erfüllen.
- **Nicht dabei:** Ausdrücke für einzelne Chat-Räume, Plugins und Einstellungen pro Benutzer sowie Zeitbereiche mit Datum.

### TIC-Dateiverteilung und FREQ

Dateien im FidoNet: Zu jeder per BinkP gelieferten Datei gehört eine `.TIC`-Steuerdatei. FREQ ist die Anforderung einer Datei bei einem Link. Beides gehört in `config/ftn.json`:

```json
"tic":  {"enabled": true, "areas": {"NODELIST": {"area": "nodelist", "name": "Nodelisten"}}},
"freq": {"enabled": true, "areas": ["utils"], "max_files": 10, "max_mb": 32, "daily": 50, "import_area": ""}
```
und pro Link `"tic_password": "..."`, `"tic_areas": ["NODELIST"]` (`"*"` = alle), `"freq": true`, optional `"freq_password": "..."`.
- **TIC-Empfang:** Die `.TIC` muss von einem bekannten Link kommen und dessen `tic_password` tragen. Der Bereich muss unter `tic.areas` stehen und dem Link erlaubt sein. Größe (`Size`) und CRC32 (`Crc`, Pflicht) werden gegen die Datei geprüft. Die Datei landet im zugeordneten BBS-Dateibereich (wird bei Bedarf angelegt; nur der Sysop darf dort hochladen). Dubletten (gleicher Inhalt) und Schleifen (unsere Adresse im `Path`) werden verworfen. `Replaces` löscht ältere Versionen im selben Bereich (nur Namensmuster, höchstens 20 Dateien). Alles Unbrauchbare landet mit seiner Datei in `data/ftn/bad`. Eine TIC, deren Datei noch fehlt, wartet bis zu 3 Tage.
- **Hub:** Mit `"hub": true` wird die Datei an alle Links weitergegeben, die den Bereich abonniert haben, nicht an den Absender und nicht an Links in `Seenby`/`Path`. `Path` und `Seenby` werden ergänzt, `Pw` und `To` pro Link neu gesetzt.
- **FREQ-Auskunft:** Ein Link mit `"freq": true` schickt eine `.REQ`-Datei, das BBS antwortet in derselben BinkP-Sitzung. Es gibt Dateien aus `data/ftn/freq/` und aus den unter `freq.areas` genannten BBS-Dateibereichen heraus, Platzhalter `*` und `?` sind erlaubt, dazu der Sondername `NODELIST`. Es gelten `max_files` pro Anfrage, `max_mb` insgesamt und `daily` Dateien pro Link und Tag. Ist `freq_password` gesetzt, muss die Anfrage `!passwort` enthalten.
- **FREQ-Anforderung:** Sysop-Menü `[W]` → `[R]`: Link wählen, Dateinamen und Passwort eingeben. Die Anforderung geht beim nächsten Anruf mit; die Antwort kommt in derselben Verbindung. Sie landet in `data/ftn/freq_in/`, oder im Dateibereich `import_area`, falls gesetzt (Dubletten werden ausgesiebt). Offene Anforderungen verfallen nach 7 Tagen.
- **Nicht dabei:** eigene Dateien über TIC an Links verteilen (nur Weiterleitung als Hub), Magic-Namen außer `NODELIST`, FREQ-Antworten bei ausgehenden Anrufen (nur beim Annehmen eines Anrufs). Der Code ist nur gegen selbst erzeugte TICs und gegen zwei Phosphor-Instanzen getestet, nicht gegen binkd, Mystic oder Synchronet.

### Spy-Modus

Sysops (Stufe 200+) können einem Anrufer live zusehen: Sysop-Menü `[N]` (Nodes) → `[S]` → Node-Nummer. Der Sysop sieht genau, was der Anrufer sieht, auch bei Anrufern über Telnet, TLS, SSH oder Web. Beim Zusehen werden seine Tasten **nicht** an den Anrufer weitergegeben. `[Q]` oder `[ESC]` beendet das Zusehen; es endet auch, wenn der Anrufer auflegt.
- **Übernahme:** Mit `[T]` tippt der Sysop für den Anrufer: Seine Tasten (Buchstaben, Enter, Pfeile, Backspace, Entf, Bild auf/ab usw.) gehen in die Sitzung des Anrufers, als hätte dieser sie gedrückt. Der Anrufer sieht sofort `*** Der Sysop (Name) tippt jetzt für dich. ***` und beim Zurückgeben `*** Der Sysop hat die Tastatur zurückgegeben. ***`. **Strg-C** gibt zurück (danach `[T]` erneut oder `[Q]` zum Beenden). Beim Auflegen oder Abbruch des Sysops wird automatisch zurückgegeben. Die Übernahme ist nicht möglich bei Anrufern ohne Anmeldung (damit kein Sysop an Passwörtern tippt), bei anderen Sysops und während einer Dateiübertragung. Das Audit-Log hält Beginn, Ende und die Anzahl der Tasten fest, nie die Tasten selbst.
- **Grenzen:** höchstens zwei Zuschauer pro Node, nicht beim eigenen Node. Passwörter sieht der Sysop nicht, sie erscheinen auch beim Anrufer nur als `*`. Dateiübertragungen werden nicht mitgesehen. Das Bild kann unvollständig sein, bis der Anrufer neu zeichnet (z. B. mit `?` im Menü).
- **Datenschutz:** Jedes Zusehen steht mit Sysop, Node, Benutzer und Dauer im Audit-Log (`data/logs/audit.log`). Der Anrufer bekommt keinen Hinweis. Wer das nicht will oder rechtlich nicht darf, schaltet es mit der Einstellung `spy_enabled` (Sysop-Menü `[C]`, oder `"spy_enabled": false` in `config/bbs.json`) ab. Auf einer öffentlichen BBS sollte in den Nutzungsbedingungen stehen, dass Sysops mitlesen können.
- **Einstellungen:** `spy_enabled` schaltet Zusehen und Übernahme ganz ab, `spy_takeover` nur die Übernahme (beide im Sysop-Menü `[C]` oder in `config/bbs.json`).
- **Nicht dabei:** Mitschnitt in eine Datei, ein Hinweis an den Anrufer schon beim bloßen Zusehen und Übernahme über das Web-Dashboard.

In der Oberfläche stellst du alles mit Eingabefeldern ein: **FidoNet → Server** (Adressen, Gegenstellen mit allen Passwörtern, Routing, Hub, Nodelist, weitere Netze), **Echomail** (Bretter, AreaFix-Bestellung) und **Dateien & FREQ** (TIC, Dateianforderungen).

- `"uplink_password"`: dein AreaFix-Passwort bei dieser Gegenstelle. „Bretter bestellen“ und „Liste anfordern“ legen damit eine Netmail an `AreaFix` in den Ausgang (braucht `netmail`).
- `"active": false`: Gegenstelle ruht; Beiträge für ihre Echos bleiben liegen.

### Mehrere Netze gleichzeitig

Die Angaben oben in `ftn.json` sind das Hauptnetz. Weitere Netze stehen unter `networks`, jedes mit eigenem Namen, eigener Adresse, eigenen Links und Echos:

```json
{
  "enabled": true, "address": "2:240/9999", "binkp_port": 24554,
  "links": [ ... ], "areas": { ... },
  "networks": [
    { "name": "fsxnet", "address": "21:1/100",
      "links": [ { "name": "fsx-Uplink", "address": "21:1/1", "host": "...", "password": "...", "packet_password": "...", "areas": ["FSX_GEN"], "netmail": true } ],
      "areas": { "FSX_GEN": { "area": "fsx_gen", "name": "fsxNet General" } } }
  ]
}
```

- Jedes Netz braucht eine **eigene Zone**, und ein Echo- oder TIC-Name darf nur in einem Netz stehen. Sonst startet die BBS mit einer Fehlermeldung nicht, und die Oberfläche speichert die Datei nicht.
- `origin`, `charset`, `max_hops` und `hub` gelten vom Hauptnetz, solange das Netz nichts Eigenes angibt. `tic`, `freq` und `nodelist` stellt jedes Netz für sich ein.
- Ein BinkP-Port bedient alle Netze (`binkp_port` nur im Hauptnetz). Das Hauptnetz muss eingeschaltet sein.
- Ordner eines weiteren Netzes: `data/ftn/nets/<name>/` (Eingang, Ausgang, Nodelist, Abos).
- Netmail geht anhand der Zone der Zieladresse ins passende Netz.

## Gateways (NNTP und E-Mail)

Alle drei Dienste sind standardmäßig aus. Der Domain-Name in `gateway_domain` bildet Adressen und Message-IDs (`handle@domain`, `<m123@domain>`).

**NNTP (Newsreader):** `"nntp_port": 1119` macht jeden Nachrichtenbereich zur Newsgruppe `bbs.<bereich>`, lesbar und beschreibbar mit Thunderbird, Pan, slrn & Co. Artikelnummer = Nachrichten-ID, Antworten werden über `References` verknüpft. Gelesen wird nach den Leserechten des Kontos, gepostet nach den Schreibrechten und dem Tageslimit. Der Absender ist immer das angemeldete Konto, nie der `From:`-Header.
- Anmeldung (`AUTHINFO USER/PASS`) nur über TLS (`"nntp_tls": true` mit Zertifikat aus `tls_cert`/`tls_key`) oder von dieser Maschine aus; sonst würden Passwörter im Klartext laufen. Fehlversuche zählen für die IP-Sperre.
- `"nntp_anonymous": true` erlaubt Lesen ohne Anmeldung (nur Bereiche mit Leselevel 0). Standard ist aus.
- Pro IP höchstens 5, insgesamt 40 Verbindungen; Zeilen über 4 KB und Artikel über 64 KB werden abgewiesen.

**SMTP-Empfang:** `"smtp_port": 2525` nimmt Mails an `handle@gateway_domain` in die private Post auf (Leerzeichen im Handle als Punkt, z. B. `max.mustermann@…`). Es werden nur Empfänger dieser Domain angenommen (kein offenes Relay), höchstens 5 Empfänger je Mail, `smtp_max_kb` Größe, 20 Mails pro Stunde und IP, 500 ungelesene Mails je Postfach. HTML-Mails werden zu Text, Steuerzeichen entfernt. Der Server spricht **kein STARTTLS und prüft kein SPF/DKIM**: für das Internet gehört ein Mail-Server (z. B. Postfix) davor, der an diesen Port weiterreicht. Port 25 braucht Root-Rechte, besser einen hohen Port.

**E-Mail senden:** Mit `relay_host`, `relay_port`, `relay_user`, `relay_password` und `relay_from` (Absenderadresse) dürfen Benutzer ab `email_level` im Nachrichtenmenü mit `[I]` Mails schicken, höchstens `email_daily` pro Tag. Absender ist die Relay-Adresse, `Reply-To` ist `handle@gateway_domain`. Das Relay-Passwort steht im Klartext in `config.json`; Datei schützen.

## Ratios und Gruppen

**Ratios (Upload-Guthaben):** Mit `"ratio_enabled": true` kosten Downloads aus Dateibereichen Guthaben, das man durch Uploads verdient. Das Guthaben ist ein Byte-Konto:
- Alle starten mit `ratio_start_mb` (Standard 5 MB). Ein freigegebener Upload bringt `Größe x ratio_factor` (Standard 2, also 2 Byte Download je Byte Upload). Ein Upload zählt erst nach der Freigabe durch den Sysop, nicht schon beim Hochladen.
- Ein Download wird nur zugelassen, wenn das Guthaben für die ganze Auswahl reicht, und nach der Übertragung für die wirklich gesendeten Dateien abgebucht. Bricht die Übertragung ab, kostet sie nichts.
- Gratis sind Sysops (Stufe 200+), Benutzer mit „befreit“, Mitglieder befreiter Gruppen und Dateibereiche mit „Gratis-Downloads“. Der Faktor gilt in dieser Reihenfolge: Wert am Benutzer, höchster Wert seiner Gruppen, Standard.
- Ist `ratio_enabled` aus, wird nichts abgebucht; Uploads sammeln trotzdem Guthaben, so dass man das Ratio später einschalten kann. Alle Werte lassen sich im Sysop-Menü unter Einstellungen ändern.
- Das Guthaben steht im Profil (`[P]` → `[I]`) und über der Dateibereichsliste. Das Profil zeigt außerdem Upload-/Download-Zähler und Gruppen. Nachträglich lässt sich nichts zurückbuchen: Löscht der Sysop eine freigegebene Datei, bleibt das Guthaben dem Uploader.
- Betroffen sind nur Dateien aus den Dateibereichen. QWK, Nachrichten und Netzwerke kosten nichts.

**Gruppen:** Sysop-Menü `[G]`. Eine Gruppe hat einen Namen (Buchstaben, Ziffern, `-`, `_`) und optional einen Ratio-Faktor, „befreit“, Zusatzminuten pro Tag und Zusatz-Download-MB pro Tag. Die Extras addieren sich über alle Gruppen eines Benutzers und gelten nur, wenn das jeweilige Tageslimit überhaupt gesetzt ist (unbegrenzt bleibt unbegrenzt).
- **Mitglieder** verwaltest du in der Gruppe (`[A]` hinzufügen, `[V]` entfernen) oder am Benutzer (`[G]`, `+name` oder `-name`).
- **Zugriff:** Nachrichten- und Dateibereiche lassen sich mit `[G]` auf Gruppen beschränken. Dann sieht und nutzt den Bereich nur, wer Mitglied einer davon ist und die Stufe erfüllt; Sysops (200+) sehen alles. Das gilt überall: Menüs, Suche, Neue Dateien, QWK, NNTP.
- **Doors:** In `config/doors.json` kann ein Door `"groups": ["Gamers"]` bekommen; es erscheint dann nur Mitgliedern.
- Am Benutzer stellt der Sysop außerdem `[C]` Guthaben (+/- MB), `[R]` eigenen Faktor und `[E]` Befreiung ein.
- Nicht dabei: Gruppen in Menüpunkten und Zugriffs-Ausdrücke (ACS) wie bei Mystic, Gruppen für Chat-Räume.

## Lightbar-Listen mit Scrollen

In Terminals mit ANSI und Menüstil „Lightbar + Hotkeys“ (Standard, Profil `M`) sind die langen Listen mit einem Balken bedienbar und scrollen, wenn sie nicht auf den Bildschirm passen: **Bereichs- und Ordnerlisten** (Nachrichten und Dateien), die **Nachrichtenliste** (`L` im Lesen), alle **Dateilisten** (Bereich, Suche, Neue Dateien, Master-Liste). Terminal ohne ANSI, Zeilenmodus, „nur Hotkeys“ und Fenster unter 8 Zeilen bekommen die klassischen nummerierten Listen.

- **Bewegen:** Pfeil hoch/runter, Bild hoch/runter, Pos1/Ende. Eine Zahl plus Enter springt zu dieser Zeile und öffnet sie. In der Fußzeile steht „3/41“ mit `^`/`v`, wenn oberhalb oder unterhalb noch Zeilen sind. `?` zeichnet neu.
- **Öffnen und zurück:** Enter oder Pfeil rechts öffnet (Ordner, Bereich, Nachricht, Dateiinfo), Q, Esc oder Pfeil links geht zurück. Der Balken merkt sich seine Zeile pro Ordner.
- **Dateilisten:** Leertaste markiert Dateien (`*`) und springt weiter; `D` (laden), `A` (Warteschlange), `Z` (ZIP-Inhalt), `V` (ansehen) gelten für die markierten, sonst für die Zeile unter dem Balken. Enter zeigt eine Infoseite. Sysops: `K` löschen, `E` bearbeiten, `M` verschieben.

## Komfort für Anrufer

- **Auto-Signatur** (Profil → `S`): bis zu `signature_lines` (Standard 3, 0 = aus) Zeilen mit je höchstens 70 Zeichen. Sie wird als `-- ` und die Zeilen an Nachrichten und private Post angehängt, die im Editor geschrieben werden (nicht an QWK-, NNTP- und Netmail-Beiträge). Leer lassen und bestätigen entfernt sie. Steuerzeichen und `|` werden bereinigt.
- **Gesendete Post** (Post → `S`): Liste mit Empfänger, Betreff und Status (gelesen, ungelesen, beim Empfänger gelöscht). Eine Post lesen, aus der eigenen Liste entfernen (`D` oder `d3`) oder **zurückziehen**, solange der Empfänger sie nicht gelesen hat. Sie verschwindet dann auch aus seinem Postfach. Bereits gelesene Post bleibt beim Empfänger. Zeigt die neuesten 100.
- **Time Bank** (Profil → `T`): Wer nicht die ganze Tageszeit braucht, zahlt Minuten ein und hebt sie an einem anderen Tag wieder ab. Das Guthaben ist auf `timebank_max_minutes` begrenzt (Standard 120, 0 = aus). Einzahlen geht nur mit der Zeit, die heute übrig ist, mindestens eine Minute bleibt stehen. Wer unbegrenzte Zeit hat, braucht die Time Bank nicht. Der Sysop kann das Guthaben in der GUI am Benutzer ändern.
- **Nachrichtensuche** (Nachrichten → `F`): Text in Betreff, Nachricht und Absender, ohne Rücksicht auf Groß-/Kleinschreibung (auch bei Umlauten). Es werden nur Bereiche durchsucht, die der Benutzer sehen darf (Stufe, Gruppen, ACS, Ordner). Höchstens 100 Treffer, neueste zuerst, durchsucht werden die letzten 20000 Nachrichten dieser Bereiche. Treffer lassen sich lesen und beantworten. Lesezeiger ändern sich dabei nicht.

- **Voting Booth** (Hauptmenü → `V`): Umfragen mit 2 bis 10 Antworten, eine Stimme pro Benutzer, anonym. Das Ergebnis (Balken und Prozent) sieht man nach der eigenen Stimme, bei geschlossenen Umfragen oder mit `0` („nur Ergebnis“). Beim Anmelden steht ein Hinweis, wenn es offene Umfragen ohne deine Stimme gibt. Der Sysop legt Umfragen im Sysop-Menü unter `V` an (Frage, Antworten, Mindeststufe), schließt oder öffnet sie (`C1`), sieht Ergebnisse (`R1`) und löscht sie samt Stimmen (`D1`). Höchstens 50 offene Umfragen gleichzeitig.
- **BBS-Liste** (Hauptmenü → `B`): Verzeichnis anderer BBSen mit Name, Adresse, Port, Sysop, Software und Beschreibung. Man blättert (`N`/`P`), sucht (`S text`, ohne Rücksicht auf Groß-/Kleinschreibung und Umlaute) und öffnet mit der Nummer die Details. Vorschlagen (`A`) dürfen Benutzer ab `bbslist_level` (Standard 10, 255 = nur Sysops), höchstens 5 wartende Vorschläge pro Benutzer. Mit `bbslist_approval` (Standard an) erscheinen sie erst nach Freigabe: im Sysop-Menü unter `K` (`V` wechselt zwischen wartend und freigegeben, `A1` gibt frei, `D1` löscht, `I1` zeigt Details). Sysops tragen direkt ein, und beim Anmelden weist die BBS Sysops auf wartende Vorschläge hin. Adressen werden geprüft (Hostname oder IP, Port 1–65535) und doppelte Adressen abgelehnt. Die BBS ruft die Adressen **nie** selbst an, die Liste dient nur zum Nachschlagen.

- **Persönliche Einstellungen** (Profil `M`, `G`, `R`, sichtbar in „Meine Daten“; der Sysop kann sie in der GUI am Benutzer setzen):
  - **Menü-Bedienung** (`M`, wechselt der Reihe nach): „Lightbar + Hotkeys“ (Standard), „nur Hotkeys“ (Liste ohne Balken, Pfeiltasten und Enter tun nichts, hilft bei Bildschirmlesern und langsamen Verbindungen) und „Taste + Enter“ (Buchstaben tippen und Enter drücken, schützt vor versehentlichen Tasten und passt zu verzögerten Verbindungen). In diesem Modus erscheint die Zeile „Befehl:“. Es gilt für alle Menüs, auch das Sysop-Menü.
  - **Bildschirmgröße** (`G`): eigene Breite (40–200) und Höhe (10–100), je 0 = automatisch vom Terminal. Sie gilt für Seitenumbrüche, Doors und die Wahl der Anzeigedatei (`.w<Breite>`). Menüs und Texte bleiben für höchstens 80 Spalten gebaut.
  - **Standard-Protokoll** (`R`, wechselt der Reihe nach): Zmodem (nur wenn `sz`/`rz` auf dem Server sind), Ymodem-Batch, Xmodem-1K, Xmodem-CRC oder „jedes Mal fragen“ (Standard). Ein festes Protokoll startet die Übertragung ohne Nachfrage, mit dem Hinweis „im Profil änderbar“. Ist es nicht verfügbar, fragt die BBS wie sonst.

## Anmeldung und neue Benutzer

Alles hier stellst du in der GUI unter „Benutzer & Anmeldung“ ein (oder in `config/bbs.json`).

- **Registrierung sperren:** `allow_new_users: false`. Wer `NEW` tippt, sieht die Anzeige `screens/closed.ans` (Datei im Theme anlegen), sonst den Standardtext.
- **Systempasswort** (`system_password`): wird vor jeder Telnet-/TLS-/Web-Anmeldung verlangt, nicht bei SSH. Drei Versuche, Fehlversuche zählen für die IP-Sperre. **Passwort für neue Benutzer** (`newuser_password`): nur für die Registrierung. Beide stehen im Klartext in `bbs.json`.
- **Menü vor der Anmeldung** (`matrix_login`): Anmelden, Neuer Benutzer oder Ende.
- **Passwort-Richtlinie:** `pw_require_upper` (Groß- und Kleinbuchstaben), `pw_require_digit`, `pw_require_symbol`, dazu `min_password`. Sie gilt bei Registrierung und Passwortwechsel. `pw_max_age_days` lässt Passwörter ablaufen: Beim nächsten Anmelden muss ein neues gewählt werden (drei Versuche, sonst wird aufgelegt, das alte darf nicht wiederverwendet werden). Vom Sysop gesetzte oder per `passwd` zurückgesetzte Passwörter gelten sofort als abgelaufen, sobald der Ablauf eingeschaltet ist.
- **Fragen bei der Registrierung:** `reg_fields` aus `real_name, email, location, address, phone, birthdate, gender`, `reg_required` für Pflichtfelder (drei Versuche, sonst Abbruch). E-Mail, Telefon, Geburtsdatum (`JJJJ-MM-TT` oder `TT.MM.JJJJ`) und Geschlecht (m/f/x) werden geprüft. Dieselben Felder erscheinen beim Bearbeiten des Profils. `min_age` verlangt das Geburtsdatum und weist Jüngere ab.
- **Gesperrte Namen und E-Mail-Adressen:** `config/banned_names.txt` und `config/banned_emails.txt` (Muster mit `*` und `?`, ein Muster pro Zeile, `#` für Kommentare). Bearbeiten in der GUI unter Werkzeuge. Ein einzelnes `*` wird ignoriert, damit sich niemand versehentlich komplett aussperrt. Gilt für die Selbstregistrierung und die E-Mail im Profil, nicht für Konten, die der Sysop anlegt.
- **E-Mail-Bestätigung** (`email_verify`, standardmäßig aus; braucht das SMTP-Relay `relay_host` und `relay_from` aus dem Abschnitt „E-Mail“, sonst bleibt sie wirkungslos):
  - Die E-Mail-Adresse wird bei der Registrierung zum Pflichtfeld. Das neue Konto bekommt nur `verify_level` (Standard 5) und danach einen sechsstelligen Code per Mail. Wer ihn eingibt, erhält `new_user_level`. Mit Enter lässt sich das aufschieben, im Profil (`B`) holt man es nach. Bis dahin erinnert die BBS bei jeder Anmeldung.
  - Der Code gilt `verify_minutes` (30), verfällt nach 5 falschen Eingaben und wird nur als Hash gespeichert, nie ins Log geschrieben. Neue Codes (`R` bei der Eingabe oder Profil `B`) gibt es höchstens `verify_daily` (5) pro Konto und Tag, mit 60 Sekunden Wartezeit dazwischen. Fehlgeschlagene Versuche zählen mit.
  - Befördert wird nur ein Konto, das noch genau die Startstufe hat. Wer schon höher steht (vom Sysop angehoben), behält seine Stufe. Ändert ein Benutzer seine Adresse, gilt sie wieder als unbestätigt, die Stufe bleibt aber.
  - Bestehende Konten gelten nach dem Update als bestätigt, damit niemand ausgesperrt wird. Der Sysop setzt den Haken in der GUI am Benutzer („E-Mail bestätigt“) von Hand. Das Profil zeigt den Status.
  - Die Mail kommt in der Sprache des Kontos und mit der Box als Absender. Die Adresse prüft die BBS streng (kein Zeilenumbruch, keine zweite Adresse), bevor sie etwas sendet.
  - Der Besitz der Adresse wird nur durch den Code belegt. Das Relay-Passwort steht im Klartext in `bbs.json`.
- **Mitteilungen:** `notify_sysop_new_user` schickt bis zu fünf Sysops eine Post mit Name, E-Mail, Ort und Herkunft, `welcome_mail` begrüßt den neuen Benutzer. Absender ist der Name der Box.
- **Mehrfach-Anmeldung:** `max_logins_per_user` (0 = unbegrenzt). Sysops sind ausgenommen, auch über SSH gilt die Grenze.
- **Fehlversuche:** Nach einem Anruf mit falschen Passwörtern warnt die BBS beim nächsten erfolgreichen Anmelden („N fehlgeschlagene Anmeldeversuche“).
- **Unsichtbar:** Sysops schalten sich im Profil mit `V` für normale Benutzer in der Online-Liste unsichtbar. Andere Sysops sehen sie mit „(unsichtbar)“.
- **Zusatzfelder am Konto:** Adresse, Telefon, Geburtsdatum, Geschlecht und eine Sysop-Notiz (nur in der GUI sichtbar). Beim Löschen eines Kontos werden sie entfernt.

## Stand

**Geplant:** die kleineren Mystic-Extras, siehe Abschnitt „Roadmap“ in [KONZEPT.md](../KONZEPT.md). Etappen A bis E (Ordner je Bereich, Mass-Upload, Indexdateien, Beschreibungsquellen, Entpacken), Texteditor und GUI-Überarbeitung sind fertig.

Phase 0–7 fertig (inkl. Lightbar-Listen, Menü-Editor mit ANSI-Dateien, FidoNet-Hub, Nodelist mit Nodediffs, TIC/FREQ, Spy-Modus, Ratios, Gruppen und ACS):
- Telnet-Server, Terminalwahl (UTF-8/CP437/ASCII), Registrierung, Login, Lightbar-Menüs, DE/EN
- Nachrichtenbereiche, private Post, One-Liner-Wand, Zeileneditor
- Dateibereiche mit Xmodem/Ymodem/Zmodem, Freigabe-Queue, Suche, Neue-Dateien-Scan
- **Admin-Konsole**, Limits pro Tag, Audit-Log, Statistik, Durchsagen, Benutzer trennen
- **Sicherung/Wiederherstellung** und täglicher **Scheduler**
- Who's online, Letzte Anrufer, Profil, IP-Sperre nach Fehlversuchen
- **Bereinigung** alter Nachrichten und Konten, **Konto-Ablauf** und **IP-Blacklist/-Whitelist**
- **Anzeigedatei-Befehl**, **Auto-Signatur**, **gesendete Post** (mit Zurückziehen), **Time Bank** und **Nachrichtensuche**
- **Telnet über TLS, SSH** und das **Plugin-System** mit zwei Beispiel-Plugins
- **Chat** (Räume, privat, Sysop-Ruf), **Doors** (Drop-Files, Pipes/PTY), **Web-Terminal** und **Web-Dashboard**
- **QWK-Offline-Mail**, **FidoNet** (Echomail, Netmail, Pakete, BinkP)
- **NNTP-Gateway** (Bereiche als Newsgruppen), **SMTP-Empfang** und **E-Mail-Versand** über ein Relay

**Noch nicht gebaut:** Siehe Roadmap in KONZEPT.md (u. a. Mitschnitte im Spy-Modus).
**Zmodem** ist mit lrzsz 0.12.20 (macOS, selbst gebaut) getestet: Upload einer Binärdatei mit 120 KB samt Steuerbytes und Telnet-IAC, Download von zwei Dateien und ein Abbruch mitten im Upload. Die Tests in `tests/test_zmodem.py` laufen nur, wenn `sz`/`rz` (oder `lsz`/`lrz`) im PATH liegen oder `LRZSZ_DIR` auf deren Ordner zeigt, sonst werden sie übersprungen. Nicht geprüft sind echte Terminalprogramme wie SyncTERM, NetRunner oder Tera Term.
Klassisches Telnet ist unverschlüsselt – Passwörter laufen im Klartext über die Leitung. Für das Internet TLS oder SSH einschalten (siehe oben). Ohne `asyncssh` werden die SSH-Tests übersprungen; mit installiertem `asyncssh` laufen auch diese.
