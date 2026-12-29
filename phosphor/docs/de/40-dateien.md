# Dateibereiche und Übertragung

Dateibereiche gibt es ab Phase 3 (`F` im Hauptmenü): Liste, Beschreibung, Suche, „Neue Dateien“, Textvorschau,
Download (mehrere Dateien auf einmal, z. B. `1,3-5`) und Upload.

**Download-Warteschlange, Master-Liste, ZIP-Inhalt** (Dateimenü `F`):

- **Warteschlange:** In jeder Dateiliste legt `A` Dateien (Nummern wie bei `D`, z. B. `1,3-5`) in die Warteschlange, auch aus verschiedenen Bereichen. Im Dateimenü zeigt `B` sie, dort laden `D` alle auf einmal (ein Protokoll, ein Übertragungsstart), `H` lädt alle und legt danach auf (nur wenn alles übertragen wurde), `R` entfernt Einträge, `C` leert sie. Höchstens 50 Dateien, die Warteschlange gilt für den laufenden Anruf. Beim Laden gelten wie immer Download-Stufe, Zugriffsausdruck, Tageslimit und Ratio. Dateien, die inzwischen gelöscht oder unsichtbar sind, fliegen vorher raus. Nur tatsächlich gesendete Dateien verlassen die Warteschlange.
- **Master-Liste** (`M`): alle Dateien aus allen Bereichen, die der Benutzer sehen darf (Stufe, Gruppen, Ausdruck, Ordner), mit Sortierung nach Name, Größe, Beliebtheit, Bereich oder neueste zuerst. Höchstens die letzten 2000 Dateien. Aus der Liste kann man wie gewohnt ansehen, laden und in die Warteschlange legen.
- **ZIP-Inhalt** (`Z` in der Dateiliste): zeigt Namen, Größen und Datum der Einträge, ohne etwas zu entpacken. Namen aus dem Archiv werden bereinigt, damit sie das Terminal nicht verstellen. Es werden höchstens 2000 Einträge gezeigt. In ZIP-Archiven tragen Textdateien (`.txt`, `.nfo`, `.diz`, `.asc`, `.ans`, `.doc`, `.md`, `.me`, `.1st`, bis 256 KB) eine Nummer: Gib sie ein, um die Datei zu lesen.

**Sysop-Dateiwerkzeuge:**

- **Mass-Import** (Sysop-Menü `S` → `J`, oder `python3 -m phosphor import-files --dir instance [--area kürzel]`): Dateien, die du in `instance/import/` ablegst, werden in die Dateibereiche übernommen. Ein Unterordner mit dem Kürzel eines Bereichs (`import/games/doom.zip`) bestimmt den Bereich, lose Dateien gehen in den Bereich, den du beim Aufruf wählst (Kommandozeile: `--area`, ohne Angabe werden sie übersprungen). Eine Beiwerk-Datei `doom.zip.desc` liefert die Beschreibung (sonst `FILE_ID.DIZ` aus dem ZIP). Wie bei Uploads gelten `file_max_mb`, Duplikate (SHA-256), ZIP-Prüfung und `scan_command`. Übernommene Dateien verlassen den Ordner, übersprungene bleiben mit Grund in der Meldung liegen. Es wird nur aus diesem festen Ordner gelesen, Symlinks und versteckte Dateien werden ignoriert, höchstens 500 Dateien pro Lauf. Importierte Dateien gelten sofort als freigegeben und bringen kein Upload-Guthaben.
- **Ändern und Verschieben** (in jeder Dateiliste, ab Stufe 200): `E` ändert Name und Beschreibung (Enter = behalten, `-` leert die Beschreibung), `M` verschiebt Dateien in einen anderen Bereich. Alles steht im Audit-Log.

| Protokoll | Voraussetzung |
|---|---|
| **Ymodem-Batch**, **Xmodem-1K**, **Xmodem-CRC** | eingebaut, läuft überall; wählt dein Terminalprogramm Ymodem-G, werden die Blöcke ohne Bestätigung gesendet |
| **Zmodem** | Programm `sz`/`rz` aus *lrzsz* muss auf dem Server installiert sein (`brew install lrzsz`, `apt install lrzsz`; im Docker-Image enthalten) |

Der Client muss Binärübertragung über Telnet unterstützen (SyncTERM, NetRunner, Tera Term u. a. tun das).
Uploads normaler Benutzer werden **erst nach Freigabe** durch den Sysop sichtbar (Sysop-Menü → „Uploads freigeben“;
abschaltbar mit `upload_approval: false`). Geprüft werden: freier Platz (`upload_min_free_mb`), Größe (`file_max_mb`), Duplikate (SHA-256),
ZIP-Integrität, `FILE_ID.DIZ` als Beschreibungsvorschlag und optional ein Virenscanner
(`scan_command`, z. B. `clamscan --no-summary {file}`; schlägt der Befehl fehl, wird die Datei abgelehnt).

## Farbige Beschreibungen

Farben aus einer `FILE_ID.DIZ` (ANSI, PCBoard `@X`, Synchronet Strg-A) und Farbcodes wie `|14` werden in Dateiliste und Einzelansicht angezeigt. Andere Steuerbefehle entfallen. In Netzdateien, Nachrichten und auf der Homepage erscheint die Beschreibung einfarbig. Abschalten: Einstellungen → Dateien → „Farbige Dateibeschreibungen“ (`desc_colors`). Dateien, die vor dieser Version eingelesen wurden, bleiben einfarbig.

## Große Archive schneller einlesen

Beim Massenupload entpackt die BBS jedes ZIP zur Probe. Unter Einstellungen → Dateien → „ZIPs beim Massenupload vollständig prüfen“ (`import_check_zip`) lässt sich das abschalten. Dann fallen beschädigte ZIPs dabei nicht mehr auf. Uploads von Benutzern werden weiterhin geprüft.

Wird die Seite währenddessen neu geladen, läuft das Einlesen weiter und der Balken erscheint wieder. Nach dem Probelauf liest „Übernehmen“ nur Dateien erneut, die sich seitdem geändert haben.
