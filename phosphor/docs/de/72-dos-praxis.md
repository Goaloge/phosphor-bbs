# DOS-Spiele: Schritt für Schritt

## Was du brauchst
- **DOSBox-X** auf dem Rechner der BBS (selbst installieren).
- Das Spiel als ZIP oder Ordner, mit dem Recht, es zu betreiben.
- Oft einen **FOSSIL-Treiber** (BNU oder X00).

## Installieren
1. Oberfläche → Doors → „DOS-Spiel installieren“.
2. ZIP oder Ordner wählen. Die Dateien landen unter `instance/doors/`.
3. Vorgeschlagenes Startprogramm und Einrichtungsprogramm prüfen.

## Einrichten
1. „DOSBox zum Einrichten öffnen“. Das Fenster erscheint auf dem Bildschirm des BBS-Rechners, nicht auf dem Rechner, an dem du das Backend bedienst. Hat ein Raspberry Pi keinen Monitor, siehst du es mit **Raspberry Pi Connect** im Browser: auf dem Pi einmal `rpi-connect on` und `rpi-connect signin`, dann auf connect.raspberrypi.com „Screen sharing“ wählen.
2. Im Setup des Spiels die Dropfile-Art wählen (`DOOR.SYS`, `DOOR32.SYS` oder `DORINFO1.DEF`) und den Ordner `C:\NODE1`.
3. COM1 als Schnittstelle angeben.
4. FOSSIL-Treiber in den Spielordner legen und im Startbefehl vor dem Spiel laden.

## Testen
1. BBS neu starten, als Testbenutzer anrufen, `G`, Spiel starten.
2. Bleibt der Schirm leer: „Fenster zeigen“ einschalten und zusehen, was DOSBox meldet.

## Betrieb
- „Nur ein Anrufer zur Zeit“ anlassen, wenn das Spiel gemeinsame Dateien schreibt.
- Höchstdauer (`max_minutes`) setzen.
- Spielstände liegen im Spielordner und sind in der Sicherung.

## Stand
Die Anbindung ist mit DOSBox-X auf dem Mac geprüft (Text in beide Richtungen), noch nicht mit einem echten Door-Spiel und nicht unter Windows oder Linux.
