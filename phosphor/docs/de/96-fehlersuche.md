# Fehlersuche

## Die BBS startet nicht
- Läuft schon eine auf demselben Port? Ändere `port` oder beende die andere.
- Meldet sie eine kaputte Datei (`bbs.json`, `ftn.json`)? Die Oberfläche zeigt das Protokoll; die vorige Fassung liegt als `.bak` daneben.

## Niemand kann sich von außen verbinden
`host` muss die richtige Schnittstelle sein, der Port in Router und Firewall freigegeben. Prüfe zuerst lokal mit `localhost`.

## Umlaute oder Rahmen sehen falsch aus
Der Zeichensatz passt nicht. Schalte `detect_terminal` aus und wähle von Hand: SyncTERM und NetRunner meist CP437, moderne Terminals UTF-8.

## Die Anmeldung wartet eine Sekunde
Das Terminal antwortet nicht auf die Erkennungsabfrage. Das ist harmlos.

## Ein neuer Menüpunkt fehlt
Du hast eine eigene `menus.json` im Instanz-Theme. Trage die Aktion dort nach (siehe „Menü-Referenz“) und prüfe mit `python3 -m phosphor menucheck`.

## Zmodem geht nicht
`sz` und `rz` (lrzsz) müssen installiert sein. Sonst Ymodem verwenden.

## Ein Door startet nicht
Protokoll ansehen. Bei DOS-Doors: Pfad zu DOSBox-X, Startbefehl und FOSSIL-Treiber prüfen, „Fenster zeigen“ einschalten.

## Ich habe mich ausgesperrt
`python3 -m phosphor passwd <Sysop>`. Bei IP-Sperre die Adresse in `config/ip_whitelist.txt` eintragen.

## Änderungen an Einstellungen wirken nicht
`bbs.json` wird beim Start gelesen: BBS neu starten. Texte, Menüs und Bilder lädt die BBS selbst neu.

## Zusatzpakete
| Zeichen | Wo weiterlesen |
|---|---|
| ZModem oder SSH fehlt | Seite „Zusatzpakete: SSH und ZModem“ |

## Protokolle und Zeitgrenzen einstellen (ab 0.41.0)

- **Protokolle** (`bbs.log`, `audit.log`): `log_level` (`warning`, `info` oder `debug`), `log_max_kb` (Größe je Datei, Standard 1000) und `log_keep` (wie viele alte Dateien, Standard 5). Sie stehen unter Einstellungen → „Sicherung & Wartung“ und gelten nach einem Neustart. Mit `warning` bleibt nur Wichtiges übrig, mit `debug` steht viel mehr drin (für die Fehlersuche). Auf einem Raspberry Pi mit kleiner SD-Karte lieber wenige und kleine Dateien.
- **BinkP-Zeiten** (Netzpost): `binkp_timeout` (Sekunden ohne Daten bis zum Abbruch, Standard 60, 10 bis 600) und `binkp_session_minutes` (längste Sitzung, Standard 15). Wer langsame Gegenstellen hat, erhöht die erste. Sie stehen unter „Zugänge“.
- **Ort der BBS** (`bbs_location`): Themes können ihn mit `|BL` anzeigen.
- **Erreichbarkeit:** Auf der Übersicht zeigt die Karte „Erreichbar unter“ zu jedem eingestellten Port, ob er auf diesem Rechner gerade antwortet (✓ oder ✗). Es wird nur kurz verbunden und nichts gesendet. Das sagt nichts über die Erreichbarkeit aus dem Internet; dafür siehe „Die BBS online stellen“.

## Das Poll-Protokoll (ab 0.44.0)

Jeder FidoNet-Anruf wird in `data/logs/fidopoll.log` mitgeschrieben, in einem Format wie bei Mystic: eine Zeile je Schritt, vorn Monat, Tag und Uhrzeit.

```
Dec 18 18:10:03 ---
Dec 18 18:10:03 Scanning 75:49/0
Dec 18 18:10:03 Queued 1 files (784 bytes) to 75:49/0
Dec 18 18:10:03 Polling BINKP node 75:49/0 (Blackice BBS)
Dec 18 18:10:03 Connecting to blackice.bbsindex.de port 24554
Dec 18 18:10:04 Connected IPV4 to 62.143.239.68
Dec 18 18:10:05 System BlackIce
Dec 18 18:10:05 Mailer Mystic/1.12A43 binkp/1.0
Dec 18 18:10:05 Sending: 00000089.su0 (784 bytes)
Dec 18 18:10:06 Session ended (1 sent, 1 rcvd, 0 skip)
```

- **Wo ansehen:** In der Oberfläche bei jedem Uplink (Netzwerk → Netze und Uplinks und Echomail) der Knopf **„Protokoll“**. Er zeigt den **letzten Anruf bei dieser Gegenstelle** und aktualisiert sich, solange ein Anruf läuft. Die ganze Datei steht unter **System → Protokoll** („FidoNet-Anrufe“). Dort lässt sich (ab 0.82.0) nach Text filtern, die Zeilenzahl wählen (200–5000), eine ältere rotierte Datei öffnen und die Anzeige anhalten.
- **Was drinsteht:** Verbindung zu Rechner und Port, die Angaben der Gegenstelle (System, SysOp, Location, Mailer, Info …), jede Datei mit Größe, das Ende der Sitzung mit gesendet, empfangen und übersprungen, und bei Fehlern der Grund (`Unable to connect: …`, `Session failed: …`). Ein eingetragener Rechner fehlt? Dann steht `No host configured for …`.
- **Anrufe bei dir:** Kommt ein Hub zu dir, steht `Incoming BINKP from <Adresse>`, `Remote is …` und das Sitzungsende.
- **Größe:** Wie die anderen Protokolle wechselt die Datei bei `log_max_kb` in die nächste und behält `log_keep` Stück.
- **Sicherheit:** Angaben der Gegenstelle werden von Steuerzeichen befreit und gekürzt, bevor sie in die Datei kommen. Sie können keine eigenen Zeilen einschmuggeln.

**Knopf „Jetzt abrufen“:** Hat sich der Rechner, Port, TLS oder das Passwort seit dem Start der BBS geändert, ruft die BBS nicht mit der alten Einstellung an, sondern meldet „gespeichert, aber die laufende BBS arbeitet noch mit der alten Einstellung … Die BBS neu starten“.

## Post für Echos ohne Brett (ab 0.45.0)

Schickt dir der Hub Nachrichten für ein Echo, das bei dir kein Brett hat (oder bei dem der Uplink nicht eingetragen ist), **wirft Phosphor sie nicht mehr weg**, sondern hebt das Paket in `data/ftn/held` auf.

- **Sehen:** Auf **Netzwerk → Bretter (Echomail)** erscheint oben „Zurückgehaltene Post: N Nachrichten“ mit den Echo-Kürzeln und ihrer Anzahl. Im Poll-Protokoll steht `Held N message(s) for echoes without a local board: …`.
- **Einsortieren:** Brett für das Echo anlegen („+ Brett“), den Uplink dort ankreuzen, speichern und die BBS neu starten. Beim nächsten Durchgang wird die wartende Post einsortiert; schon vorhandene Nachrichten werden nicht doppelt angelegt.
- **Aufräumen:** Zurückgehaltene Post wird nach 30 Tagen gelöscht und ist auf 5000 Pakete und 256 MB begrenzt. Ist die Grenze erreicht, steht eine Warnung im Betriebsprotokoll, und neue Pakete werden wie früher verworfen.
- **Wichtig:** Das gilt nur für Post, die ab 0.45.0 ankommt. Was ein früherer Abruf schon verworfen hat, ist nicht mehr da.

## Dateien, die keine Post sind (ab 0.45.0)

`.tic`-Steuerdateien, Knotenlisten (zum Beispiel `BBSNnode.011`) und andere Dateien, die der Hub mitschickt, aber keine Nachrichtenpakete sind, landen in `data/ftn/other` und nicht mehr als „unbrauchbar“ in `bad`. Das ist kein Fehler. Sie werden nach 30 Tagen gelöscht. Wer sie verarbeiten will, schaltet unter **Netzwerk → Dateien (TIC, FREQ)** TIC ein. Eine abgelehnte Dateianforderung (`.req`) bleibt weiter in `bad`.

## Anruf bricht ab: „unexpected data frame“ (behoben in 0.45.1)

Hatte der Hub einen großen Rückstau, brach der Anruf mit `Session failed: unexpected data frame` ab, sobald er eine zu große Datei anbot. Phosphor lehnt solche Dateien mit M_SKIP ab, der Hub schickte aber schon die ersten Datenblöcke, und die galten als Fehler. Jetzt werden sie ignoriert, im Poll-Protokoll steht `Skipping <Datei> (… bytes): <Grund>` (zu groß oder zu wenig freier Platz), und der Anruf läuft weiter. Die abgelehnte Datei bleibt beim Hub liegen. Seit 0.46.0 liegt die Grenze bei 1 GB (vorher 32 MB), siehe unten.

- **Mehrere Netze bei demselben Hub** rufen jetzt **nacheinander** an, nicht gleichzeitig. Warten sie, steht `Waiting: another call to <Hub> port <n> is still running`.
- **Bricht ein Anruf ab,** steht im Poll-Protokoll zusätzlich `Last frames: …`: die letzten Rahmen mit Richtung (`<` vom Hub, `>` von dir), Art, Dateiname und Größe, **nie Passwörter**. Damit lässt sich sehen, was der Hub zuletzt geschickt hat. Schick mir diese Zeile, wenn ein Anruf abbricht.

## Rückstau beim Hub: große Bündel (ab 0.46.0)

Bei der ersten Verbindung hat ein Hub oft Tage an Post für dich gesammelt, als **Wochentags-Bündel** (`….mo0` bis `….su0`, ZIP) von mehreren zehn oder hundert MB. Phosphor holt sie jetzt ab und verarbeitet sie **Paket für Paket**, ohne die BBS dabei anzuhalten: Telnet-Sitzungen laufen weiter. Grenzen: 1 GB je Datei, 2 GB je Anruf, mindestens 512 MB bleiben auf der Platte frei.

- **Was mit Post für Echos ohne Brett passiert,** stellst du je Netz ein: **Netzwerk → Netze und Uplinks → „Post für Echos ohne Brett“**.
  - **Automatisch** (Standard): normale Post wird aufgehoben, Post aus großen Bündeln (ab 32 MB) wird verworfen. Ein Rückstau besteht fast nur aus Echos, die du nie bestellt hast, und würde sonst die Ablage füllen.
  - **Immer aufheben:** alles wartet in `data/ftn/held` (30 Tage, 5000 Pakete, 256 MB; ist sie voll, wird der Rest verworfen).
  - **Immer verwerfen:** nur Post für vorhandene Bretter bleibt.
- **Was verworfen wurde,** steht auf **Netzwerk → Bretter (Echomail)** („Verworfene Post“ mit den häufigsten Echos) und als `Dropped …` im Poll-Protokoll. Willst du eines davon lesen, lege ein Brett an und bestelle es per AreaFix.
- **Pakete mit sehr vielen Nachrichten** sind erlaubt (bis 50 000 je Paket, vorher 2000). Sehr stark gepackte Einträge (Verhältnis über 400:1 bei mehr als 1 MB) gelten als Zip-Bombe und kommen nach `bad`.
- **Dauer:** Rund 30 000 Nachrichten pro Sekunde auf einem Mac, auf einem Raspberry Pi deutlich weniger. Ein Bündel von mehreren hundert MB kann Minuten dauern.

### Einzelne kaputte Pakete in einem Bündel

Ein Bündel (`.mo0`, `.tu0` …) enthält oft Tausende Pakete. Ist eines davon kaputt, wird **nur dieses** übersprungen und gezählt; alle anderen werden verarbeitet und das Bündel danach gelöscht. Im Betriebsprotokoll steht dazu „kaputte Pakete übersprungen“, im Ordner `data/ftn/nets/<Netz>/bad` liegen bis zu drei Muster zur Untersuchung. Fehler, die für die ganze Datei gelten (falsches Paketpasswort, unbekannter Absender), lassen weiter das ganze Bündel in `bad` landen.

## Wie groß werden die Protokolle?
`bbs.log`, `audit.log` und `fidopoll.log` wachsen nie endlos: bei `log_max_kb` (Standard 1000 KB) beginnt eine neue Datei, höchstens `log_keep` alte (Standard 5) bleiben. Das sind mit den Vorgaben rund 6 MB je Protokoll. `run.out` (Konsolenausgabe, wenn die Oberfläche die BBS startet) wird bei jedem Start und ab 0.68.2 auch bei `log_max_kb` geleert. Als Dienst unter Linux schreibt die BBS zusätzlich ins Systemjournal, dessen Größe das System begrenzt. Protokolle fremder Programme in Door-Ordnern verwaltet die BBS nicht.
