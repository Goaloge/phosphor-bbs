# Mass-Upload und Beschreibungen

Kopiere die Dateien in den Ordner eines Bereichs und lies sie ein: GUI (Bereiche → „Neue Dateien einlesen“), Sysop-Menü `S` → `E`, Zeitplan (Einstellungen → „Mass-Upload täglich um“) oder Kommandozeile, erst als Probelauf:

```bash
python3 -m phosphor mass-upload --dir instance --dry-run
```

```bash
python3 -m phosphor mass-upload --dir instance
```

Die Dateien bleiben, wo sie sind. Nur Namen mit unerlaubten Zeichen (auch Umlaute) oder über 80 Zeichen werden angepasst, die Endung bleibt. Doppelte Inhalte, leere Dateien, defekte ZIPs und Scanner-Funde werden nicht eingetragen und bleiben liegen. Die Größengrenze für Uploads gilt hier nicht. Der Zeitplan überspringt Dateien, die in den letzten zwei Minuten geändert wurden. Einstellbar: Uploader-Name, Text bei fehlender Beschreibung, Ignorierliste.

**Beschreibungen** (auch bei Upload und `import/`), der erste Treffer gewinnt: `<name>.desc`, `FILE_ID.DIZ` im ZIP, `DESC.SDI` im ZIP, `DESCRIPT.ION` im Ordner, Indexdatei (`FILES.BBS`), ZIP-Kommentar. Reihenfolge unter Einstellungen änderbar. Bis 4 Zeilen à 60 Zeichen.

**Indexdateien:** Liegt `FILES.BBS` (Name einstellbar, z. B. auch `00index.txt`) im Ordner, liefert sie die Beschreibungen; sie selbst wird nicht als Datei eingetragen. Format `auto` überspringt Größe und Datum hinter dem Namen und setzt eingerückte Zeilen (auch mit `|`) fort; feste Vorlagen `inline`, `pcboard`, `gtpower` und `custom` sind einstellbar. Der Probelauf zeigt, was ankommt. Optional: Beschreibungen schon eingetragener Dateien aus der Liste aktualisieren, und eine vollständig eingelesene Liste nach `data/backups/` wegräumen (beides standardmäßig aus).

## Audiodateien

Hat eine hochgeladene oder eingelesene Audiodatei keine andere Beschreibung, liest die BBS ihre Metadaten: MP3, WAV, FLAC, OGG/Opus und M4A liefern Interpret, Titel, Album, Jahr, Genre, Länge und Bitrate, soweit vorhanden; Tracker-Module (MOD, XM, S3M, IT) ihren Titel. Ein ZIP mit Audiodateien bekommt eine Titelliste (höchstens 20 Titel). Eine `.desc`-Datei, `FILE_ID.DIZ` und die übrigen Quellen haben Vorrang. Abschalten: Einstellungen → „Beschreibung aus Audio-Metadaten“. RAR, 7z und andere Archive werden dafür nicht geöffnet.
