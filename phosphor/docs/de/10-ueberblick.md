# Überblick und erste Schritte

Phosphor BBS ist eine Mailbox im Stil von Mystic BBS. Anrufer verbinden sich mit einem Terminalprogramm, lesen und schreiben Nachrichten, laden Dateien, chatten und spielen Door-Games. Du als Betreiber heißt **Sysop**.

## Begriffe in zwei Minuten
- **Instanz:** der Ordner mit allem, was zu deiner BBS gehört (Einstellungen, Datenbank, Dateien, eigene Themes, Doors). Standard ist `instance`.
- **Node:** eine Leitung. Jeder gleichzeitige Anrufer belegt eine.
- **Stufe (Level):** Zahl von 0 bis 255, die Rechte regelt. Ab **200** ist man Sysop.
- **Bereich:** ein Nachrichtenbrett oder eine Dateiablage. Bereiche liegen in **Ordnern**.
- **Theme:** Aussehen und Texte (Menüs, Sprachen, ANSI-Bilder).
- **Door:** ein externes Programm, meist ein Spiel.

## In fünf Schritten zur laufenden BBS
1. **Einrichten.** Entweder die Steuer-Oberfläche starten (`python3 -m phosphor app`, sie fragt Name, Sysop und Passwort ab) oder `python3 -m phosphor init`.
2. **Starten.** In der Oberfläche „▶ Starten“ oder `python3 -m phosphor run`.
3. **Selbst anrufen.** In der Oberfläche „Lokal anrufen“, im Terminal `python3 -m phosphor local`, oder mit SyncTERM auf `localhost`, Port 2323.
4. **Bereiche anlegen.** Oberfläche → Bereiche. Mindestens ein Nachrichtenbereich und ein Dateibereich.
5. **Sichern.** Die tägliche Sicherung ist ab Werk um 03:30 aktiv. Sofort geht es unter Werkzeuge → Sicherung jetzt.

## Bevor Fremde anrufen
- Ändere nichts am Netzwerkzugang, ohne das Kapitel „Sicherheit und Verschlüsselung“ gelesen zu haben: Telnet überträgt Passwörter im Klartext.
- Lege fest, wer sich registrieren darf (Kapitel „Benutzer, Rechte und Anmeldung“).
- Arbeite die Datei `CHECKLISTE.md` im Projektordner mit echten Terminalprogrammen durch.

## Sprache der Oberfläche

Die Steuer-Oberfläche gibt es auf Deutsch und Englisch. Beim ersten Öffnen richtet sie sich nach der Sprache des Browsers. Umschalten kannst du links unten in der Seitenleiste; bei der Einrichtung ist die Sprache das erste Feld. Die Wahl wird in der BBS gespeichert. Sie ändert nur die Oberfläche, nicht die Sprache der BBS für Anrufer.
