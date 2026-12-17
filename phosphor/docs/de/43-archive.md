# Archive lesen und entpacken

ZIP und TAR (auch `.tar.gz`, `.tar.bz2`, `.tar.xz`) gehen ohne Zusatzprogramm. RAR, 7z, ARJ, LZH und ZOO brauchen das jeweilige Programm (`unrar`, `7z`, `arj`, `lha`, `zoo`); die Befehle stehen unter Einstellungen → „Externe Entpacker“. In der Dateiliste zeigt `Z` den Inhalt, der Sysop entpackt mit `X` in einen Dateibereich. Auf der Kommandozeile:

```bash
python3 -m phosphor unpack paket.zip --area kuerzel --dir instance
```

Das Archiv bleibt erhalten. Ordner im Archiv werden nicht übernommen (Bereiche sind flach), gleiche Namen bekommen `(2)`, und wie beim Import gelten Duplikatprüfung und Virenscan. Entpackt wird in einen temporären Ordner mit Grenzen für Größe, Anzahl und Größenverhältnis (Zip-Bombe); Pfade, die hinausführen, brechen ab, Links werden verworfen, aus dem Archiv wird nichts ausgeführt. Bei externen Programmen kann die BBS Pfade erst nach dem Entpacken prüfen: benutze aktuelle Versionen. Einzelne Dateien aus einem Archiv herunterladen geht noch nicht.

## Alte Formate: ARJ, LHA, 7z, RAR

ZIP und TAR kann die BBS selbst. Für alles andere am einfachsten **7-Zip** installieren, es öffnet 7z, ARJ, LHA/LZH, RAR und CAB:

| System | Befehl |
|---|---|
| macOS | `brew install sevenzip` (oder „Zusatzpakete installieren.command“) |
| Linux | `sudo apt-get install 7zip` (ältere: `p7zip-full`) |
| Windows | `winget install 7zip.7zip` |

Ohne 7-Zip springt `bsdtar` ein (auf dem Mac und in Windows 10 als `tar.exe` schon da): 7z, LHA und CAB, RAR nur teilweise, **kein ARJ**. Was auf deinem Rechner geht, zeigt:

```
python3 -m phosphor archivers --dir instance
```

Die BBS sucht zuerst das unter `archivers` eingetragene Programm, sonst 7-Zip, dann `bsdtar`. Mit einem dieser Programme liest sie beim Upload die `FILE_ID.DIZ` aus dem Archiv und schlägt sie als Beschreibung vor. ZOO braucht weiterhin `zoo`.

Für schon vorhandene Dateien ohne Beschreibung (erst ansehen, mit `--apply` speichern):

```
python3 -m phosphor descriptions --dir instance
```

## Warnung bei fehlendem Entpacker

Fehlt für 7z, ARJ, LHA/LZH oder RAR ein Programm, steht das beim Start im Protokoll und in der Steuer-Oberfläche unter „Übersicht“. Unter Windows genügt ein Doppelklick auf `Entpacker installieren.bat`; sie fragt vorher und installiert 7-Zip mit `winget`.
