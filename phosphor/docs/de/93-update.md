# Auf eine neue Version aktualisieren

1. Unter „Änderungen nach Version“ lesen, was sich ändert.
2. BBS stoppen und sichern (`python3 -m phosphor backup`).
3. Neuen Programmstand einspielen; die Instanz bleibt, wo sie ist.
4. BBS starten. Die Datenbank wird automatisch umgestellt und lässt sich danach nicht mehr mit der alten Version benutzen; zurück geht es nur über die Sicherung.
5. Eigene `menus.json` um neue Punkte ergänzen und `python3 -m phosphor menucheck` ausführen.

Die Version steht in der Oberfläche unten, bei `python3 -m phosphor --version` und in diesem Handbuch. Die BBS selbst sucht **nicht** im Internet nach Updates. Die **Steuer-Oberfläche** weist auf der Übersicht und neben der Version darauf hin, wenn es eine neuere gibt: Sie fragt dafür höchstens alle 12 Stunden bei GitHub nach der neuesten Version (anonym, ohne Daten der BBS) und lädt oder installiert **nichts**. Ausschalten: Einstellungen → „Auf neue Versionen hinweisen“.

## So spielst du das Update ein

- **Raspberry Pi und andere Debian-Systeme** (Paket `.deb`): Datei von der Release-Seite laden und installieren, danach den Dienst neu starten:

```bash
wget https://github.com/Goaloge/phosphor-bbs/releases/download/vX.Y.Z/phosphor-bbs_X.Y.Z_all.deb
sudo apt install ./phosphor-bbs_X.Y.Z_all.deb
sudo systemctl restart phosphor-bbs
```

- **Windows, macOS, Linux (ZIP bzw. tar.gz):** neues Paket laden, entpacken und die Programmdateien ersetzen. Der Ordner mit deiner BBS (`instance` bzw. `~/bbs`) bleibt unverändert; vorher sichern.
