# Lokaler Login

Als Sysop direkt in die eigene BBS, ohne Telnet-Programm und ohne Passwort tippen zu müssen. Es gibt zwei Wege, beide bei **laufender** BBS:

```bash
python3 -m phosphor local --dir instance            # Sysop-Konsole im Terminalfenster (macOS/Linux)
python3 -m phosphor local --dir instance --user alice   # als anderes Konto
```

- **Terminal:** Der Befehl öffnet eine echte Sitzung (sie erscheint in „Wer ist online“, Chat, Spy und Limits gelten wie bei jedem Anrufer). Tastatur, Pfeiltasten und Fenstergröße werden durchgereicht; die Sprache kommt aus dem Konto, der Zeichensatz aus deinem Terminal (UTF-8, CP437, sonst ASCII). Beenden: normal abmelden oder **Strg-]** (trennt sofort). Ohne Terminalfenster, bei abgeschaltetem Telnet-Port oder ohne laufende BBS bricht der Befehl mit einer klaren Meldung ab.
- **GUI:** Auf dem Reiter „Start“ öffnet **📞 Lokal anrufen** das Web-Terminal in einem neuen Browserfenster, schon als Sysop angemeldet. Ist das Web-Terminal aus, fragt die GUI vorher, ob sie es einschalten darf (nur für diesen Rechner, freier Port ab 8080, die BBS startet dabei neu).

**Sicherheit:** Beide Wege nutzen ein **einmaliges Ticket**. Es entsteht als Datei in `data/local/` (nur für den Besitzer lesbar, nur als SHA-256 gespeichert), gilt 60 Sekunden und lässt sich genau einmal einlösen. Die BBS löst Tickets **nur für Verbindungen von 127.0.0.1/::1** ein, nie über das Netz. Wer nur die Telnet- oder Web-Ports erreicht, kann keine Datei im Instanz-Ordner anlegen und hat daher nie ein Ticket. Gesperrte Konten und das interne Netzwerk-Konto werden abgewiesen, höchstens 20 Tickets liegen gleichzeitig offen. Hinter einem **Reverse-Proxy auf demselben Rechner** (der alle Besucher als 127.0.0.1 weitergibt) ist ein Ticket trotzdem nur mit Dateizugriff auf den Server nutzbar. Abschalten: `local_login` in den Einstellungen (Zugänge) oder `"local_login": false` in `bbs.json`. Das Ticket steht in der Adresse des Browserfensters (`#local=…`) und wird von der Seite sofort wieder entfernt.
