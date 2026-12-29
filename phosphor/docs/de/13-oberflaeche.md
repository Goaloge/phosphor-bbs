# Die Steuer-Oberfläche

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

**Einstellungen:** Oben wählst du die Gruppe, darunter bei langen Gruppen den Reiter, zum Beispiel „Benutzer & Anmeldung“ und dann „Passwörter“. Keine Seite hat mehr als zwölf Felder. Das Suchfeld darüber findet jede Einstellung nach Name oder Erklärung und springt zum richtigen Reiter. **Speichern** übernimmt die Änderungen aus allen Reitern.

- **Übersicht:** Starten, Stoppen, Neu starten, **Lokal anrufen** (siehe „Lokaler Login“), Zahlen (online, Benutzer, Nachrichten, Dateien, Anrufe heute), **Wer ist online** mit Knoten, Name, Zugang, Adresse, Dauer und Bereich und einem **Trennen**-Knopf, **Aufmerksamkeit** (Warnungen mit „Öffnen“), letzte Anrufer, **Programme und Zusatzpakete** (siehe unten) und aktive Ports. Die Online-Liste liefert die BBS selbst (`data/online.json`, alle paar Sekunden); Trennen läuft über eine Anfrage in `data/control/`, die die BBS innerhalb von 2 Sekunden ausführt und nur dann, wenn am Knoten noch derselbe Anrufer sitzt. Warnungen gibt es für: fehlendes Mail-Relay bei eingeschalteter E-Mail-Bestätigung, fehlendes oder ablaufendes TLS-Zertifikat, Telnet ohne Verschlüsselung im Netz, SSH ohne `asyncssh`, Web-Terminal von außen, keine oder alte Sicherung (über 7 Tage), wartende Uploads und BBS-Listen-Vorschläge, wenig freien Platz. Läuft die BBS außerhalb der Oberfläche (Terminal, Docker), zeigt die Übersicht sie trotzdem als online und weist darauf hin. **Reiter** (ab 0.52.0): **Übersicht**, **Statistik** (Anrufe, Nachrichten und neue Benutzer der letzten 14 Tage, Anmeldungen nach Uhrzeit, Fleißigste und größte Bretter), **Live-Netz** (wer ist gerade verbunden; je Netz Ordner mit Eingang, Ausgang, Zurückgehaltenem, Abgelegtem und Defektem, je Uplink der letzte Anruf mit „Jetzt abrufen“) und **Ereignisse** (das Jüngste aus Betriebsprotokoll und Verwaltung, filterbar nach Anrufer, Netz, Verwaltung, Fehler). Die Seitenleiste nennt die Gruppe jetzt **Netzwerk** (vorher „FidoNet“), weil sie für jedes Netz gilt. Die Benutzerzahl zählt nur echte Konten, nicht das Netz-Konto und nicht gelöschte.
- **Benutzer:** Liste mit Suche; pro Benutzer Stufe, Sprache, Stammdaten, Sperre, Limits (Minuten, Download-MB, Ratio-Faktor, Ratio-Befreiung), Gruppen, Passwort setzen, Guthaben ändern, Konto löschen (anonymisiert, Beiträge bleiben) und neue Benutzer anlegen. Der letzte aktive Sysop lässt sich nicht sperren, herabstufen oder löschen.
- **Stufen:** Limits und Rechte je Sicherheitsstufe in einer Tabelle (siehe „Tageslimits“).
- **Gruppen:** anlegen, ändern, löschen; Ratio-Faktor, Befreiung, Zusatzminuten und Zusatz-Download-MB; Mitglieder per Häkchen.
- **Bereiche:** Nachrichten- und Dateibereiche als **Ordnerbaum** (siehe unten): Ordner und Unterordner anlegen, mit ▲ ▼ sortieren, Bereiche und Ordner verschieben, Stufen, Zugriffs-Ausdrücke (werden geprüft und mit Fehlerposition abgelehnt), Gratis-Downloads und Beschränkung auf Gruppen einstellen. Löschen geht nur bei leeren Bereichen und Ordnern. Das Kürzel eines Bereichs lässt sich nach dem Anlegen nicht mehr ändern.
- **Menüs:** Menü-Editor (siehe „Eigene Menüs und ANSI-Bilder“): eigene Menüs anlegen, eingebaute ändern oder zurücksetzen, ANSI-Dateien hochladen oder als Text anlegen.
- **Texte:** Texteditor für alle Texte der BBS (Deutsch und Englisch nebeneinander). Mit Suche (Schlüssel oder Text), Filter nach Bereich und „nur geänderte“. Ein Klick öffnet den Editor mit **Farbwähler** (|00–|15 Vordergrund, |16–|23 Hintergrund; ein Klick färbt den markierten Text; ohne Markierung ersetzt er den Farbcode an der Einfügestelle, am Textende den letzten; alle Codes sind unten im Fenster erklärt), Knöpfen für die Platzhalter (`|UN`, `|BN` … und die `{platzhalter}` dieses Textes) und einer **Vorschau** im 80-Spalten-Terminal mit Beispielwerten. Gespeichert wird nur, was geändert ist, als Überschreibung in `instance/themes/<Theme>/lang/<sprache>.json`; das eingebaute Theme bleibt unberührt. „Standardtext einsetzen“ holt den eingebauten Text ins Feld, „Auf Standard zurücksetzen“ verwirft die Änderung. Geprüft wird vor dem Speichern: keine Steuerzeichen, höchstens 2000 Zeichen, nur die Platzhalter, die der Text schon hat, ausgewogene Klammern. Unbekannte Farbcodes (zum Beispiel `|99`) warnen nur. **Die laufende BBS liest geänderte Texte, Menüs und Bilder innerhalb weniger Sekunden selbst neu, auch für Angemeldete, ein Neustart ist nicht nötig.** Ist eine Datei kaputt, bleibt der alte Stand aktiv, bis sie repariert ist (Eintrag im Audit-Log).
- **Umfragen:** Voting Booth verwalten. Neue Umfrage mit Frage, 2 bis 10 Antworten (eine pro Zeile) und Mindeststufe; ein Klick auf eine Umfrage zeigt die Ergebnisse als Balken (nur Summen, nie wer wie gestimmt hat) und bietet „Umfrage beenden/wieder öffnen“ und Löschen samt Stimmen. Höchstens 50 offene Umfragen.
- **BBS-Liste:** Reiter „Wartend“ und „Freigegeben“ mit Zähler. Vorschläge von Benutzern prüfen, bei Bedarf ändern und mit „Freigeben“ übernehmen (geänderte Felder werden dabei mitgespeichert), eigene Einträge anlegen, ändern und löschen. Adressen werden wie in der BBS geprüft (Hostname oder IP, Port 1–65535, keine doppelten Adressen), höchstens 2000 Einträge.
- **Einstellungen:** alle Felder aus `bbs.json` in Gruppen, mit Hilfetext und Prüfung (Zahlenbereiche, Uhrzeiten, doppelte Ports, Sprachen). Fehler erscheinen direkt am Feld, gespeichert wird erst, wenn alles stimmt. „Speichern & neu starten“ übernimmt die Änderungen sofort.
- **FidoNet und Doors:** (ab 0.43.0 mit Knopf „Jetzt abrufen“ je Uplink und Anzeige des letzten Anrufs) Eingabefelder statt Text (Netzwerk → Netze und Uplinks, Echomail, Dateien & FREQ; System → Doors). Vor dem Speichern wird mit dem echten Lader der BBS geprüft; die alte Datei bleibt als `.bak` erhalten.
- **Protokoll:** `bbs.log`, `audit.log`, die Start-Ausgabe und die FidoNet-Anrufe, aktualisiert sich selbst. Unter „Weitere Protokolle“ stehen alle anderen `*.log`- und `*.out`-Dateien der Instanz (Door-, Netz-, Web-Protokolle) mit Größe zur Auswahl. Dazu Suchfilter, 200 bis 5000 Zeilen, ältere (rotierte) Dateien und Anhalten.
- **Werkzeuge:** Sicherung jetzt, TLS-Zertifikat erzeugen, Passwort zurücksetzen (nur bei gestoppter BBS).

Die BBS läuft als eigener Prozess und bleibt an, wenn du die Oberfläche beendest (Strg-C im Terminal); beim nächsten Öffnen findet die Oberfläche sie wieder (`data/gui.pid`). **Sicherheit:** Die Oberfläche lauscht nur auf `127.0.0.1`, die Adresse enthält ein zufälliges Token, das bei jedem Start neu entsteht; Host- und Origin-Prüfung schützen vor fremden Webseiten. Gedacht für den Rechner, auf dem die BBS läuft. Für den Zugriff von einem anderen Rechner nimm einen SSH-Tunnel (`ssh -L 8765:127.0.0.1:8765 …` mit `--port 8765`), nie eine Freigabe im Netz. Die Verwaltung schreibt direkt in die Datenbank, auch bei laufender BBS, und protokolliert jede Änderung mit `[GUI]` im `audit.log`. **Sperren und Löschen trennen angemeldete Anrufer automatisch:** Die BBS prüft alle 2 Sekunden die Konten der angemeldeten Anrufer gegen die Datenbank (`Server.check_accounts`), zeigt einen Hinweis („Dein Konto wurde vom Sysop gesperrt“ bzw. „Dieses Konto existiert nicht mehr“) und legt auf. Mitten in einer Dateiübertragung kommt kein Hinweis, damit der Datenstrom nicht gestört wird. Eine geänderte Stufe gilt für laufende Anrufer sofort (ein herabgestufter Sysop verliert das Sysop-Menü). Andere Änderungen (Gruppen, Limits, Sprache) bemerken Angemeldete teils erst beim nächsten Anruf. Die Prüfung steht im Audit-Log (`account watch: disconnected ...`) und läuft nur, solange die BBS läuft. Nicht enthalten: Wiederherstellen aus Sicherung (BBS stoppen, dann `python3 -m phosphor restore`), Dateien freigeben/löschen und Nachrichten moderieren (Sysop-Menü der BBS) und `plugins`-Einstellungen (nur per Datei).

## Programme und Zusatzpakete

Auf der Übersicht zeigt die Karte „Programme und Zusatzpakete“, was auf diesem Rechner vorhanden ist: **Zmodem** (`lrzsz`), **Entpacker** (7-Zip für 7z, ARJ, LHA, RAR, CAB), **DOSBox-X** für DOS-Doors, **asyncssh** für SSH, **openssl** für TLS-Zertifikate und **pywebview** für das App-Fenster (nicht auf dem Mac). Jede Zeile ist grün (✓ installiert), grau (– nicht installiert, optional) oder rot (✗ fehlt, obwohl deine Einstellungen es brauchen, zum Beispiel ein SSH-Port ohne `asyncssh` oder eine DOS-Door ohne DOSBox-X).

Fehlt etwas, steht darunter der **Installationsbefehl für dein System** mit einem Knopf „Kopieren“; unter „Auf anderen Systemen“ stehen die Befehle für Linux, macOS und Windows. Du fügst ihn in ein Terminal ein. Die BBS installiert nie selbst etwas. Beispiele für den Raspberry Pi:

```bash
sudo apt install lrzsz 7zip dosbox-x python3-asyncssh
```

Danach die BBS neu starten (`sudo systemctl restart phosphor-bbs`). Auf älteren Systemen heißt das Paket für 7-Zip `p7zip-full`.

## Der Bereich „Sicherung“

Unter **System → Sicherung** steht alles beisammen: wann zuletzt gesichert wurde, Warnungen, Zeitplan und die vorhandenen Sicherungen mit Knopf zum **Herunterladen**. In manchen App-Fenstern startet der Download nicht, dann die Oberfläche im Browser öffnen.

**Zweites Ziel** (empfohlen, denn `data/backups` liegt auf demselben Datenträger): ein Ordner auf USB-Stick, externer Platte, eingebundenem Netzlaufwerk (NFS, SMB) oder ein Ordner, den ein Cloud-Programm abgleicht. Beim Speichern legt die BBS dort die Datei `.phosphor-backup` ab. Fehlt sie später (Stick abgezogen, Laufwerk nicht eingehängt), wird nichts geschrieben und der Bereich meldet es. Ins Ziel kommen die Archive (gleiche Anzahl wie lokal) und, wenn eingeschaltet, die Dateibereiche unter `files/` und `files-extern/`: nur Neues und Geändertes, gelöscht wird dort nie etwas.

**Befehl nach der Sicherung:** läuft ohne Shell, `{file}` wird durch das Archiv ersetzt, zum Beispiel `rclone copy {file} cloud:bbs` oder `scp {file} user@server:sicherung/`. Er bekommt keine Eingabe, Passwortabfragen gehen also nicht.

Archive sind **nicht verschlüsselt** und enthalten Passwörter und Benutzerdaten. Wiederherstellen: BBS stoppen, `python3 -m phosphor restore DATEI`; abgeglichene Dateibereiche kopierst du einfach zurück nach `data/files`.

## Leitungen und Monitor

Die Übersicht zeigt jede Node in einer Zeile: wer drin ist oder dass sie auf Anrufer wartet. Ein Sysop-Ruf ist orange markiert.

Der Reiter „Monitor“ zeigt für 7, 30 oder 90 Tage Verbindungen, Anmeldungen, verschiedene Adressen, abgewiesene und ohne Anmeldung beendete Anrufe, die mittlere Dauer, den Empfang je Netz, die meistgeladenen Dateien (insgesamt), Nodelisten und die letzten Sitzungen. Gezählt wird ab Version 1.0.23. IP-Adressen werden dafür nicht gespeichert, nur eine Kennung, die mit einem Schlüssel dieser Instanz berechnet wird (`data/monitor.salt`). Einträge werden nach 90 Tagen beim Start der BBS gelöscht.
