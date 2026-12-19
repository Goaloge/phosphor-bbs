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

## Freigeben direkt im Auswahlfenster (ab 0.71.1)
Wählst du beim Dateibereich einen Ordner, der noch nicht freigegeben ist, erscheint im Fenster ein Hinweis mit **Ordner freigeben**. Er trägt den Ordner unter „Weitere erlaubte Ordner“ ein. Für die laufende BBS gilt das nach einem Neustart. Ordner, die die BBS selbst enthalten, sowie System- und versteckte Ordner werden nicht freigegeben.

## Externe Festplatte beim Start einbinden (Raspberry Pi und Linux)
Die Datei `/etc/fstab` legt fest, welche Laufwerke beim Start eingebunden werden. Platte anschließen (am besten mit eigenem Netzteil) und auf dem Rechner der BBS anmelden.

**1. Platte erkennen.** `UUID` und `FSTYPE` notieren:

```bash
lsblk -o NAME,SIZE,FSTYPE,LABEL,UUID,MOUNTPOINT
```

**2. Einhängeordner anlegen.** `chattr +i` verhindert, dass ohne Platte etwas auf der SD-Karte landet:

```bash
sudo mkdir -p /mnt/bbs-platte
sudo chattr +i /mnt/bbs-platte
```

**3. Eintrag machen.** Zuerst eine Kopie sichern:

```bash
sudo cp /etc/fstab /etc/fstab.sicherung
sudo nano /etc/fstab
```

Ganz unten **eine** Zeile anfügen. Bei `ext4`:

```
UUID=DEINE-UUID /mnt/bbs-platte ext4 defaults,nofail,x-systemd.device-timeout=15,x-systemd.before=phosphor-bbs.service 0 2
```

Bei `exfat` (ersetze BENUTZER durch den Benutzer der BBS, zu sehen mit `whoami`):

```
UUID=DEINE-UUID /mnt/bbs-platte exfat defaults,nofail,x-systemd.device-timeout=15,x-systemd.before=phosphor-bbs.service,uid=BENUTZER,gid=BENUTZER 0 0
```

Speichern mit Strg+O und Enter, beenden mit Strg+X. `nofail` lässt den Rechner auch ohne Platte starten.

**4. Testen, noch vor einem Neustart.** Bei einer Fehlermeldung nicht neu starten, sondern die Zeile prüfen:

```bash
sudo systemctl daemon-reload && sudo mount -a && findmnt /mnt/bbs-platte
```

**5. Nur bei `ext4`: Schreibrecht geben.**

```bash
sudo chown BENUTZER:BENUTZER /mnt/bbs-platte
```

Danach in der BBS `/mnt/bbs-platte` freigeben (siehe oben) und den Rechner einmal neu starten, um alles zu prüfen.

Platten mit NTFS oder anderem Format gehören nicht in diese Zeilen. Eine Umstellung auf `ext4` bedeutet Formatieren, **dabei gehen alle Daten auf der Platte verloren**. Ordner auf der Platte sind nicht in der Sicherung der BBS enthalten.
