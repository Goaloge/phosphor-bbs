# Auf eine neue Version aktualisieren

1. Unter „Änderungen nach Version“ lesen, was sich ändert.
2. BBS stoppen und sichern (`python3 -m phosphor backup`).
3. Neuen Programmstand einspielen; die Instanz bleibt, wo sie ist.
4. BBS starten. Die Datenbank wird automatisch umgestellt und lässt sich danach nicht mehr mit der alten Version benutzen; zurück geht es nur über die Sicherung.
5. Eigene `menus.json` um neue Punkte ergänzen und `python3 -m phosphor menucheck` ausführen.

Die Version steht in der Oberfläche unten, bei `python3 -m phosphor --version` und in diesem Handbuch. Die BBS sucht **nicht** selbst im Internet nach Updates.
