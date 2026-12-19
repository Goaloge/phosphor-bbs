# Wo die Dateien liegen

## Wo die Dateien liegen

Jeder Dateibereich hat einen Ordner. Ohne eigenen Pfad ist das `<zentraler Ordner>/<kürzel>/`. Den zentralen Ordner stellst du mit `files_dir` ein (Oberfläche: Einstellungen → „Zentraler Dateiordner“), leer = `data/files/areas`. Schreibweise wie im System: `/Volumes/Platte/BBS`, `/srv/bbs/files`, `D:\\BBS\\Files` (direkt in `bbs.json` mit doppeltem Backslash). Beim Ändern bleiben vorhandene Dateien liegen; erst `python3 -m phosphor files-relocate --all` (Probelauf), dann mit `--apply`. Ein alter Ordner außerhalb der Instanz muss bis dahin in `file_roots` stehen. Ordner außerhalb von `data/files` fehlen in der Sicherung. Nachrichten liegen nicht in Ordnern, sondern in der Datenbank `data/bbs.db`.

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

## Neuen Ordner anlegen (ab 0.68.1)
Im Fenster **Auswählen …** gibst du unten einen Namen ein und drückst **+ Neuer Ordner**. Der Ordner entsteht im gerade gezeigten Verzeichnis und wird sofort geöffnet; mit **Diesen Ordner wählen** übernimmst du ihn. Ein Dateibereich darf nur unterhalb von `data/files` oder eines Eintrags in `file_roots` liegen.
