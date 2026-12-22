# Sicherung und Wiederherstellung

Täglich automatisch (`backup_time` 03:30, `cleanup_time` 04:00, leer = aus): Die Sicherung ist ein konsistenter Schnappschuss der Datenbank
plus `config/`, `themes/`, `doors/` (ganze Door-Ordner samt Spielständen) und optional `data/files/` als `data/backups/phosphor-*.tar.gz` (die letzten `backup_keep` bleiben).
Die Wartung entfernt alte Anrufprotokolle (`keep_calls_days`), alte Temp-Dateien und verwaiste Upload-Dateien.

Im Backend gibt es dafür den Bereich **System → Sicherung** (Stand, Zeitplan, zweites Ziel auf USB-Stick oder Netzlaufwerk, Herunterladen); er ist unter „Die Oberfläche“ beschrieben.

## Befehle und Wiederherstellung

```bash
python3 -m phosphor backup                          # Sicherung jetzt (BBS darf laufen)
python3 -m phosphor restore instance/data/backups/phosphor-DATUM.tar.gz   # BBS vorher stoppen!
python3 -m phosphor passwd Sysop                    # Passwort zurücksetzen, wenn man ausgesperrt ist
```

Beim Zurückspielen wird jeder gesicherte Door-Ordner komplett ersetzt, später installierte Doors bleiben. Doors außerhalb von `<instanz>/doors` werden nicht gesichert. Läuft bei der Sicherung gerade ein `single`-Door, steht eine Warnung im Protokoll, weil der Spielstand unvollständig sein kann.

Die Wiederherstellung prüft das Archiv (keine fremden Pfade, keine Links) und behält die alte Datenbank als `bbs.db.before-restore`.
