# Spurlos – Hacker-Door für Phosphor BBS

Du bist Hacker in einer Stadt, deren altes Datennetz kaum noch jemand bewacht. Nimm Aufträge an, plane eine
Verbindung über Relais, knacke Passwort, Firewall und Verschlüsselung – und lösche deine Spuren, bevor die
**Rückverfolgung** dich findet. Rüste deinen Rechner auf, steige in der Rangliste auf.
Deutsch und Englisch, ANSI 80×24, nur Python-Standardbibliothek (ab 3.9). *English summary at the bottom.*

Das Prinzip (Verbindungskette, Rückverfolgung gegen die Uhr, Logs löschen) ist vom Schreibtisch-Hacken
klassischer Hacker-Spiele inspiriert; Welt, Namen und Texte sind eigen.

## Stand: alle 5 Etappen gebaut (Kern, Wirtschaft, Mehrspieler, Kampagnen und Saison, Politur)

- 6 Komponenten und 5 Werkzeuge zum Aufrüsten (Kosten, Verschleiß, Reparatur, Stromrechnung)
- Auftragsbrett (täglich neu, bis zu 3 gleichzeitig), 16 Server in 4 Regionen
- Hack-Szene in Echtzeit: Sicherungen umgehen, Aktion, Logs löschen, Relais kappen, trennen
- 30 Aktionen pro Tag, Ruf und Rang, Verdacht, Rangliste, „Im Netz“-Anzeige, Neuigkeiten
- mehrere Nodes gleichzeitig (jede Aktion ist eine SQLite-Transaktion)
- Ruhemodus für langsame Verbindungen (Rückverfolgung halb so schnell, Beute 70 %)

Etappe 2 dazu:
- Daten nach Einbrüchen (Geheimdaten, Zugangsdaten), Hehler „Frau Pfeiffer“, Speicher begrenzt durch die Festplatte
- Kneipe mit Gerüchten (zu 80 % wahr), Tagespreise, Tagesereignisse (Stromausfall, Prüfung, Ausverkauf)
- Basteln (billiger, kann scheitern), Flüsterer-Werkzeug, 24 Server in 6 Regionen, Merkspiel in der Szene

Etappe 3 dazu:
- Post an andere Hacker (auch offline), Funk (Chat, aktualisiert sich selbst)
- Angriffe auf andere Rechner, auch wenn der Besitzer offline ist: Er legt seine Abwehr vorher fest; Beute höchstens
  10 % seiner Credits; Neulingsschutz, Tageslimits, kein Ruf für Angriffe auf viel Schwächere
- Bleiben Logs offen, steht der Angreifer im Bericht des Opfers, sonst „keine Spur“
- Rechner als Relais freigeben: andere gehen über dich (+2 Cr), du siehst, wer es war (wenn er Logs liegen ließ)
- Teams (bis 6, Gründung 200 Cr, Kasse), Spielermarkt für Daten (5 % Gebühr)

Etappe 4 dazu:
- 3 Konzern-Kampagnen mit je 4 Aufträgen und Geschichte; sie liefern „Gutachten-Seiten“ für das ganze Netz
- Saison („Winter“, 75 Tage): ab Tag 60 Frost (Strom teurer, Rückverfolgung schneller). Ende: 120 Seiten gesammelt =
  Netz gerettet, sonst Große Abschaltung. Epilog, Ewige Liste, eine Woche Tauwetter, dann weicher Neustart
  (Erbstück bis Stufe 3, Ruf auf ein Zehntel, höchstens 50)
- Razzia bei Verdacht ab 80 (20 % pro Tag: Credits weg, keine Aktionen)
- Sysop-Werkzeug: `python3 spurlos.py --admin status|end|restart|days N|export NAME|delete NAME`
- Balance-Simulation: `python3 simulate.py 30 75` (KI-Hacker, zeigt Einkommen, Ruf, Anteil erwischter Einbrüche)

Etappe 5 dazu:
- Netzkarte, Rechnerbild in der Werkstatt, Tresen in der Kneipe, Titel mit Regen-Animation, Ergebnisbilder,
  blinkende Razzia, zwei Epilog-Bilder; alle Bildschirme sind auf 80×24 geprüft
- ASCII-Modus ohne Sonderzeichen (im Test geprüft), Hinweis bei zu kleinem Fenster, Menü zeichnet sich selbst neu
- Hilfe in drei Seiten; „Meine Daten“ und „Konto löschen“ im Spiel (Datenschutz)

Nicht gebaut aus dem Konzept: Live-Duelle, Teamkrieg, Akten/Spezialgebiete.

## Installieren

Den Ordner `phosphor/games/spurlos` auf den Rechner der BBS kopieren und das Skript mit dem **Instanzordner**
aufrufen (dem mit `config/bbs.json`):

```bash
python3 phosphor/games/spurlos/install.py instance
```

Linux/Raspberry Pi als Benutzer der BBS: `sudo -u BBSBENUTZER python3 phosphor/games/spurlos/install.py /pfad/zur/instanz`.
Windows: `py phosphor\games\spurlos\install.py instance`.

Danach steht **[S] Spurlos** im Spielemenü (`[G]`). Das Skript

- kopiert das Spiel nach `<instanz>/doors/spurlos/`,
- sichert `config/doors.json` als `doors.json.vor-spurlos-<Zeit>` und ergänzt einen Eintrag (andere Doors bleiben),
- bricht ab, wenn die Taste belegt ist: `--key X` wählt eine andere, `--level 20` setzt die Mindeststufe.

Aktualisieren: `install.py` erneut aufrufen (Spielstand und eigene Anpassungen bleiben).
Entfernen: `install.py <instanz> --uninstall` (Spielstand bleibt in `doors/spurlos/data/spurlos.db`).

## Tests

```bash
python3 -m unittest discover -s phosphor/games/spurlos/tests
```

## Datenschutz

Gespeichert werden nur das BBS-Handle und Spielwerte. Keine Namen, E-Mail-Adressen oder IPs.

## English

Spurlos ("Traceless") is a hacker door game: take contracts, chain relays, break password, firewall and
encryption with your tools, then wipe your logs before the real-time trace reaches you. Upgrade your rig and
climb the ranking; several nodes can play at once. Install with
`python3 phosphor/games/spurlos/install.py <instance>`; it backs up `config/doors.json` first and adds menu key **S**.
