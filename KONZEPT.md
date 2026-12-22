# BBS-Mailbox-System (Telnet) – Konzept

Name: **Phosphor BBS** (Paket `phosphor`)
Vorbild: Mystic BBS · Ziel: **einfach in der Bedienung, mächtig in den Möglichkeiten**

---

## 1. Leitidee

| Prinzip | Bedeutung |
|---|---|
| **Einfach für Anrufer** | Lightbar-Menüs (Pfeiltasten) *und* Hotkeys, Hilfe überall, funktioniert auch mit einfachem Terminal (ASCII) |
| **Einfach für den Sysop** | Setup in 5 Minuten, Web-/Terminal-Admin, vernünftige Standardwerte, kein Konfig-Dschungel |
| **Mächtig unter der Haube** | Themes, Skript-Plugins, Doors, Netzwerke, API – alles optional zuschaltbar |
| **Modern + Retro** | Telnet/ANSI-Feeling, aber SQLite, TLS/SSH, Unicode (UTF-8 & CP437), sichere Passwörter |

**Grundsatz:** Alles Komplexe ist *Opt-in*. Ein neuer Sysop startet mit einem fertigen Standard-BBS; Tiefe kommt über Module.

---

## 2. Funktionsumfang (aus Mystic BBS abgeleitet)

Priorität: **M** = Muss (MVP), **S** = Soll (Ausbau), **K** = Kann (später)

### 2.1 Verbindung & Server
- **M** Telnet-Server (inkl. IAC-Verhandlung: NAWS, TTYPE, ECHO, SGA, Binary)
- **M** Mehrere Nodes/Sessions parallel (Limit konfigurierbar)
- **M** Terminal-Erkennung: ANSI/ASCII, 80x25 bis variable Größe, CP437 ↔ UTF-8
- **S** SSH-Server, TLS-Telnet
- **S** RLogin, WebSocket-/Web-Terminal (xterm.js) für Browser-Zugang
- **S** IP-Sperren, Rate-Limits, Fail2ban-artig, Max-Verbindungen pro IP
- **K** Gateway nach außen (Telnet-Client zu anderen BBSen)

### 2.2 Benutzer & Sicherheit
- **M** Registrierung (neuer Benutzer-Dialog, konfigurierbare Fragen)
- **M** Login, Passwort-Hashing (Argon2/PBKDF2), Sperren nach Fehlversuchen
- **M** Sicherheitsstufen (0–255) + Flags/Gruppen für Zugriff auf Menüs, Bereiche, Dateien
- **M** Benutzerprofil, Einstellungen (Terminal, Sprache, Theme, Signatur)
- **S** Neue-Benutzer-Freischaltung durch Sysop, E-Mail-Verifizierung
- **S** Zeitlimits, Tageslimits (Zeit, Downloads, Nachrichten), Credits/Ratios
- **S** Benutzerlisten, „Wer ist online“, Last Callers
- **K** 2FA (TOTP), SSH-Key-Login

### 2.3 Menüsystem (Herzstück)
- **M** Unbegrenzt viele Menüs, definiert in Textdateien (YAML/TOML) → leicht editierbar
- **M** Lightbar-Menüs + Hotkeys + Befehlszeile
- **M** ANSI-Header/-Footer pro Menü, Zugriffsbedingungen (Level/Flags)
- **S** Menübefehle: Untermenü, Nachrichten, Dateien, Door, Skript, Anzeige, Logout …
- **S** Dynamische Menüs (Einträge je nach Rechten ein-/ausgeblendet)

### 2.4 Nachrichtenbereiche
- **M** Foren/Message Bases (Gruppen → Bereiche), lesen, antworten, neu schreiben
- **M** Neue-Nachrichten-Scan beim Login, „Lesezeiger“ je Benutzer
- **M** Private Mails zwischen Benutzern (E-Mail-Bereich)
- **S** Threading, Suche, Zitieren, Anhänge
- **S** Vollbild-Editor (Zeileneditor als MVP, später ANSI-Fullscreen mit Zitat-Fenster)
- **S** Moderatoren je Bereich, Pflichtlektüre, Anonyme/Alias-Bereiche
- **K** Netzwerke: **FidoNet/FTN** (BinkP-Mailer, Tosser, Echomail/Netmail), **QWK/QWKE**, NNTP-Spiegel, SMTP/POP3-Gateway

### 2.5 Dateibereiche
- **M** Dateigruppen/-bereiche, Listen, Beschreibung, Upload/Download
- **M** Protokolle: **Zmodem**, Ymodem, Xmodem (über externe `lrzsz` bzw. interne Implementierung)
- **S** Lightbar-Dateiliste, Mehrfachauswahl/Warenkorb, Neue-Dateien-Scan
- **S** Archivprüfung (zip-Test), Virenscan-Hook, `FILE_ID.DIZ`-Import, Bewertungen
- **S** Upload-Quarantäne, Freigabe durch Sysop, Ratio/Credits
- **K** FTP/HTTP-Zugriff, Fileechos (FTN)

### 2.6 Echtzeit & Soziales
- **M** „Wer ist online“, Sysop-Chat (Page)
- **S** Multi-Node-Chat/Chatrooms, private Direktnachrichten (Node zu Node)
- **S** One-Liner-Wand, Gästebuch, Umfragen (Voting Booth)
- **K** IRC-Bridge, Discord/Matrix-Bridge

### 2.7 Doors & Spiele
- **S** Door-Schnittstelle: Drop-Files (`DOOR.SYS`, `DORINFO1.DEF`) + stdin/stdout über PTY
- **S** Native Plugin-Spiele (Python), z. B. Lord-artig, Tic-Tac-Toe, Trivia
- **K** DOS-Doors via DOSBox-Wrapper, Door-Netzwerke (InterBBS)

### 2.8 Anzeige, Themes, Sprache
- **M** ANSI/ASCII-Anzeigedateien mit **MCI-Codes** (Platzhalter wie `|UN` Benutzername, `|TL` Zeit)
- **M** Themes (Ordner mit Menüs, Prompts, ANSI-Screens, Farben) – mehrere gleichzeitig, Nutzer wählt
- **S** Mehrsprachigkeit (DE/EN) über Sprachdateien
- **S** Prompt-Editor, Farbschemata, animiertes ANSI (Baud-Emulation optional)

### 2.9 Erweiterbarkeit
- **M** Plugin-System in **Python** (Hooks: `on_login`, `on_message_post`, `on_menu_command` …)
- **S** Event-Scheduler (Cron-artig): Wartung, Backups, Statistik, Netzwerk-Abholung
- **S** REST-/Webhook-API (für Webseite, Bots, Benachrichtigungen)
- **K** Eigene Skriptsprache wie Mystic **MPL** – *bewusst nicht*, Python ersetzt das

### 2.10 Administration (Sysop)
- **M** Admin-Konsole im Terminal (ANSI, Pop-up-Menüs) – wie Mystic „mystic -cfg“
- **S** Web-Admin-Oberfläche (Benutzer, Bereiche, Logs, Live-Nodes)
- **M** Logging (Zugriff, Fehler, Sicherheit), Statistiken
- **S** Backups (DB + Dateien), Import/Export, Wartungsjobs (Packen, Aufräumen)
- **S** Sysop-Tools: Benutzer sperren/kicken, Spy-Modus (Session mitlesen), Broadcast

---

## 3. Architektur

```
 Anrufer ──Telnet/SSH/WebTerm──▶ ┌────────────────────────────────┐
                                 │  Connection Layer (asyncio)     │
                                 │  Telnet-/SSH-/WS-Protokolle     │
                                 └──────────────┬─────────────────┘
                                                ▼
                                 ┌────────────────────────────────┐
                                 │  Session / Node Manager         │
                                 │  Terminal-Abstraktion (ANSI)    │
                                 └──────────────┬─────────────────┘
                                                ▼
        ┌─────────────┬────────────┬────────────┴──┬───────────┬──────────┐
        │ Menu Engine │ Messages   │ Files/Transfer │ Chat/Who  │ Doors    │
        └─────────────┴────────────┴───────────────┴───────────┴──────────┘
                                                ▼
        ┌────────────────────────────────────────────────────────────────┐
        │ Core: Auth · Rechte · Themes/MCI · Plugins/Hooks · Scheduler   │
        └──────────────────────────────┬─────────────────────────────────┘
                                       ▼
                        SQLite (WAL) + Dateisystem (files/, themes/)
        Admin-Konsole (Terminal)   ·   Web-Admin/API (FastAPI)
```

**Wichtige Designentscheidungen**
1. **Ein Prozess, asyncio:** Jede Verbindung ist eine Coroutine → einfach, schlank, hunderte Nodes möglich.
2. **Terminal-Abstraktion:** Alle Ausgaben laufen über eine `Screen`-Klasse (Farben, Cursor, Lightbar), die CP437/UTF-8/ASCII selbst konvertiert.
3. **Daten:** SQLite statt vieler Binärdateien (Mystic nutzt eigene Formate) → robust, abfragbar, Backup = eine Datei.
4. **Konfiguration als Text** (TOML/YAML) + Admin-Konsole, die dieselben Dateien schreibt.
5. **Plugins statt Monolith:** Chat, Doors, Netzwerke, Spiele sind Module mit festem Interface.
6. **Sicherheit von Anfang an:** Argon2, Eingabe-Sanitizing (ANSI-Injection!), Rate-Limits, Doors in Sandbox/eigener Nutzer.

---

## 4. Technologie-Empfehlung

| Bereich | Wahl | Begründung |
|---|---|---|
| Sprache | **Python 3.12+** | Schnell entwickelt, gute Async-Libs, Plugins in derselben Sprache; läuft auf macOS/Linux/Raspberry Pi |
| Netzwerk | `asyncio` + eigener Telnet-Layer (`telnetlib3` als Referenz), `asyncssh` | Volle Kontrolle über IAC/NAWS |
| Datenbank | **SQLite (WAL)** + `aiosqlite`, Migrationen mit Alembic o. ä. | Null Setup |
| Web-Admin/API | **FastAPI** + schlankes Frontend | Optionaler zweiter Port |
| Konfiguration | TOML/YAML + Pydantic-Validierung | Fehler früh erkennen |
| Transfers | `lrzsz` (sz/rz) über PTY, später eigene Zmodem-Implementierung | Bewährt, schneller Start |
| Tests | `pytest` + simulierter Telnet-Client | Reproduzierbar |
| Deployment | Docker + systemd-Unit | Ein Befehl zum Starten |

*Alternative:* Go (eine Binärdatei, sehr performant) – aber Plugins/Skripting wären aufwändiger. Rust ebenso. Python ist hier der beste Kompromiss.

---

## 5. Projektstruktur (geplant)

```
BBS/
├─ KONZEPT.md
├─ pyproject.toml
├─ config/            # bbs.toml, Menüs, Bereiche
├─ themes/default/    # ANSI-Screens, Menüs, Prompts, Sprachen
├─ data/              # SQLite-DB, Logs, Uploads
├─ phosphor/
│  ├─ server/         # Telnet, SSH, WebSocket
│  ├─ terminal/       # Screen, ANSI, Lightbar, Zeichensätze
│  ├─ core/           # Auth, Rechte, Sessions, Events, Plugins
│  ├─ menus/          # Menü-Engine
│  ├─ messages/       # Foren, Mail, (später FTN/QWK)
│  ├─ files/          # Dateibereiche, Transfers
│  ├─ chat/           # Online, Chat, Pages
│  ├─ doors/          # Door-Runner, Dropfiles
│  ├─ admin/          # Admin-Konsole + Web
│  └─ plugins/        # Beispiele: oneliner, voting, spiele
└─ tests/
```

---

## 6. Bedienkonzept („einfach“)

**Anrufer**
- Beim Verbinden: automatische Terminalerkennung, kurzer Willkommens-Screen.
- Hauptmenü mit **Pfeiltasten + Enter** *oder* **Buchstaben-Hotkey**; `?` zeigt immer Hilfe.
- Einheitliche Tasten überall: `Q` zurück, `?` Hilfe, `Ctrl-C` Abbruch.
- Neue Benutzer: Assistent in max. 6 Schritten; Gast-Zugang optional.

**Sysop**
- `python -m phosphor init` → Assistent legt Config, Standard-Theme, Sysop-Konto an.
- `python -m phosphor run` → BBS läuft auf Port 2323.
- Admin-Konsole per Terminal oder Web: Bereiche, Benutzer, Menüs, Themes ohne Dateien zu editieren (Dateien bleiben aber editierbar für Profis).

---

## 7. Umsetzungsplan (Phasen)

| Phase | Inhalt | Ergebnis |
|---|---|---|
| **0** | Projektgerüst, Config, Logging, Tests | Lauffähiges Skelett |
| **1 – MVP** | Telnet-Server, Terminal/ANSI, Login/Registrierung, Menü-Engine, Theme/MCI | Man kann anrufen, sich anmelden, navigieren |
| **2 – Kommunikation** | Nachrichtenbereiche, private Mail, Who’s Online, Sysop-Chat, One-Liner | Echte Mailbox |
| **3 – Dateien** | Dateibereiche, Zmodem, Neue-Dateien-Scan, Quarantäne | Up-/Download |
| **4 – Admin** | Admin-Konsole, Rechte/Limits, Backups, Scheduler | Komfortabler Betrieb |
| **5 – Erweiterung** | Plugin-API, Doors, Chatrooms, Web-Admin/-Terminal, SSH | Vielseitig |
| **6 – Netzwerk** | QWK, FTN/FidoNet (BinkP), NNTP/SMTP-Gateway | Verbund mit anderen BBSen |

Jede Phase endet mit lauffähigem, getestetem Stand.

---

## 8. Entscheidungen (getroffen)

1. **Sprache:** Python. Bewusst *nur Standardbibliothek* und Python ≥ 3.9 (läuft ohne Installation auf Mac, Pi, Windows, Docker). Konfiguration daher als JSON statt TOML.
2. **Oberfläche:** Deutsch und Englisch, Auswahl beim Verbinden; weitere Sprachen = eine JSON-Datei.
3. **Plattformen:** macOS, Linux, Raspberry Pi, Windows, Docker.
4. **Netzwerk (FidoNet/QWK):** fest eingeplant (Phase 6); Datenmodell und Plugin-Hooks werden darauf ausgelegt.
5. **Name:** Phosphor BBS (Anspielung auf das grüne Leuchten alter Röhrenmonitore).

**Umsetzungsstand:** Phase 0 bis 7 sind fertig (siehe README, inkl. NNTP/SMTP-Gateways, FidoNet-Hub-Betrieb, Nodelist mit Nodediffs, TIC/FREQ, Spy-Modus, Ratios, Gruppen und Zugriffs-Ausdrücke). Offen sind nur noch Erweiterungen (z. B. Mitschnitt im Spy-Modus).

## 9. Lücken gegenüber dem Mystic-Wiki (Stand 2026-12-15)

Nach Abgleich mit dem Mystic-Wiki (Menü-Befehlsreferenz, Konfigurationsseiten, ACS, Login-Ablauf, Menüs, Anzeigedateien, MUTIL, Benutzer-Editor) fehlen in Phosphor vor allem:

1. **Betrieb** (gebaut: Nachrichten nach Anzahl/Alter bereinigen, inaktive Benutzer bereinigen, Konto-Ablauf, IP-Blacklist/-Whitelist). Offen: Country-Blocking (braucht Geodaten), generische zeitgesteuerte Ereignisse, Top-Listen und Dateiliste erzeugen.
2. **Anmeldung** (gebaut: Matrix-Login, Systempasswort, Passwort für neue Benutzer, „Geschlossen“-Anzeige, Passwort-Richtlinie samt Ablauf, konfigurierbare Fragen mit Pflichtfeldern und Mindestalter, Sysop-Benachrichtigung, Willkommens-Post, gesperrte Namen/E-Mails, unsichtbar, Mehrfach-Login-Regel, Warnung bei Fehlversuchen). E-Mail-Bestätigung per Code gebaut. Offen: automatische Terminal-Erkennung, Zeitfenster (Hours Start/End).
3. **Nachrichten** (gebaut: Suche, Auto-Signatur, gesendete Post mit Zurückziehen, Vollbild-Editor mit Zitatfenster seit 2026-12-16). Offen: Quick-Scan/Index, Newscan-Auswahl pro Benutzer, Rundmail, Entwürfe, Twit-Filter, Threads, Origin-/Tear-Zeilen, Netmail-Flags, Anhänge.
4. **Dateien** (gebaut: Download-Warteschlange über Bereiche, ZIP-Inhalt, Master-Dateiliste mit Sortierung). Gebaut sind auch die Sysop-Werkzeuge (Mass-Import aus `import/`, Name/Beschreibung ändern, Dateien verschieben). Offen: Master-Liste als Datei herunterladen, Validierungsstatus, Datei an Benutzer senden, Ymodem-G, FileFix.
5. **Menüs** (gebaut: Menübefehl zum Anzeigen von Dateien, mehrere Aktionen pro Punkt, Auto-Ausführung beim Betreten, Gosub/Return mit Tiefenbremse, Start-Menü pro Benutzer, Menü-Prüfung `menucheck`). Offen: Timer, Grid- und Prompt-Menüs, Bedingungen innerhalb einer Kette.
6. **Anzeigedateien** (gebaut: Zufallsvarianten `.v<N>`, Terminalbreite `.w<N>`, `prelogin`, `login1-9`, `sl<Stufe>`, `birthday`, `closed`). Offen: Baudraten-Emulation, Anzeigen nach Flags, Einstellung pro Benutzer.
7. **Benutzer** (gebaut: Time Bank, Stammdaten, Menü-Bedienung, Bildschirmgröße, Standard-Protokoll). Offen: Validierungsstatus, Archivtyp (QWK kennt nur ZIP), Flags (bei uns Gruppen).
8. **Zusatzfunktionen:** Voting Booth und BBS-Liste sind gebaut (auch in der GUI verwaltbar). Offen: ausgehende Telnet/SSH/Rlogin-Verbindungen (riskant, nur mit Zielliste), mehrere BBS-Listen, Pflicht-Umfragen beim Login.
9. **Server:** FTP, POP3, Rlogin, weitere BinkP-Optionen, mehrere Instanzen je Server.
10. **Netzwerk:** QWK-Netz zwischen BBSen (mit QWKE), Echomail-Gruppen, Echo-Tracker, Auto-Hatch.

Bewusst anders gelöst: MPL/MPY durch Python-Plugins, Flags durch Gruppen, Message-/File-Groups durch Ordnerbäume. Die ausführliche Liste mit Aufwand steht im Vault (`Mystic-Vergleich.md`).

## 10. Roadmap (geplant, noch nicht gebaut)

Vom Sysop gewünscht (2026-12-15, Punkt 4 am 2026-12-16). Die ersten drei Vorhaben leben in der Steuer-Oberfläche (GUI) und schreiben in den Instanz-Ordner (`themes/<theme>/`), nie in das eingebaute Theme.

1. **Überarbeitung der GUI** (**gebaut**: eigene App mit Webansicht, Seitenleiste in Gruppen, Übersicht mit Online-Liste und Trennen, Suche ⌘K, eigene Dialoge, Hell/Dunkel; **nicht gebaut**: Aufteilen der `index.html` in Module und eine Windows/Linux-App, die getestet ist).
   - Navigation: die zwölf Reiter in Gruppen ordnen (Betrieb, Benutzer & Bereiche, Aussehen, Netzwerk, System), Suche über alle Einstellungen.
   - Übersichtsseite: Status, wer ist online (mit Trennen-Knopf), letzte Anrufer, Warnungen (Zertifikat läuft ab, Mail-Relay fehlt, Sicherung alt).
   - Einheitliche Dialoge, Tastaturbedienung, Hell/Dunkel, Bedienung auf kleinen Fenstern, Beschriftungen für Screenreader.
   - Technisch: die eine `index.html` in Module teilen, die Regel „Formulare sind ungespeichert, solange sie offen sind“ zentral umsetzen (siehe Fallstricke im Vault).
2. **Texteditor für BBS-Texte** (**gebaut**, Reiter „Texte“; offen bleiben nur Feinheiten wie eine Gesamt-Vorschau mehrerer Texte nebeneinander).
   - Reiter „Texte“: alle Sprachschlüssel (`lang/*.json`) mit Suche und Filter nach Bereich (Menü, Dateien, Nachrichten …), Deutsch und Englisch nebeneinander.
   - Änderungen landen als Überschreibung in `instance/themes/<theme>/lang/`; „Zurücksetzen“ stellt den Standardtext wieder her; fehlende Übersetzungen werden markiert.
   - **Farbgestaltung:** Farbwähler, der die Pipe-Codes (`|12`, `|20` …) einfügt, Vorschau im 80-Spalten-Terminal mit den Platzhaltern (`|BN`, `|UN` …), Prüfung der `{platzhalter}` und der Länge.
3. **ANSI-Editor** (Aufwand groß). ✅ gebaut (2026-12-16; `ansiart.py` und Reiter „ANSI-Editor“; ohne Ebenen, Speichern als Pipe-Text, `.ans` als Export nach `export/`).
   - Zeichenfläche im Browser (80×24 und größer): CP437-Zeichenpalette, 16 Vorder- und 8 Hintergrundfarben, Halbblock-Pinsel, Linie, Rechteck, Füllen, Text, Auswählen/Kopieren/Verschieben, Rückgängig.
   - Laden und Speichern von `screens/*.ans` (CP437 mit SAUCE, auch Pipe-Code-Export), Benennung mit Sprache, Breite und Variante (`.de`, `.w132`, `.v2`).
   - Menü-Bilder: Menüpunkte (`x`/`y`) per Klick auf das Bild setzen, Vorschau mit den echten Texten und dem Balken, Prüfung auf freie Flächen (`art_labels`).
   - Offen zu klären: Import fremder `.ans`-Dateien (Schutz vor sehr großen Dateien), Ebenen ja/nein.

4. **Dateibereiche auf der Festplatte: Ordner je Bereich, Originalnamen, Mass-Upload, Beschreibungen, Entpacken** (Aufwand groß, in Etappen). Vom Sysop gewünscht (2026-12-16), nach Recherche im Mystic-Wiki (File Base Editor, File Base Settings, MUTIL: Mass Upload, Import FILES.BBS, File Toss, File Sort, Pack File Bases) und zu den Beschreibungsformaten.
   - **Ausgangslage heute:** Die BBS legt jede Datei als `data/files/<Nummer>` ab, der Originalname steht nur in der Datenbank. Der Sysop kann den Ordner nicht von Hand befüllen, und ein Backup der Dateien ohne Datenbank ist wertlos.
   - **Etappe A: Pfad je Dateibereich, Originalnamen** ✅ gebaut (2026-12-16). Abweichungen vom Vorschlag: Standardordner ist `data/files/areas/<kürzel>/`, Altdateien ziehen nicht automatisch um (`files-relocate`), bei gleichem Namen entsteht `name (2).ext`, ein Mindest-Platz für Uploads fehlt noch. Jeder Dateibereich bekommt ein Feld „Pfad“ (wie „File Path“ in Mystic), die BBS legt die Dateien dort mit ihrem **Originalnamen** ab. Vorschlag: Standard `data/files/<kürzel>/`, anderer Pfad möglich (zum Beispiel externe Platte oder Docker-Volume), aber nur unterhalb erlaubter Wurzeln (`file_roots` in `bbs.json`). Der Ordnerbaum der Bereiche (Menüs, Zugriffsrechte) bleibt davon getrennt: Ein Bereich hat einen Pfad, ein Ordner im Baum nicht.
     - Zu klären und zu sichern: Namenskonflikte im selben Bereich (Mystic erlaubt keine Duplikate; Dupe-Scan „aktueller Bereich“ oder „alle“), Groß/Klein-Schreibung (macOS und Windows gleichen, Linux nicht), Dateinamen weiter bereinigen (kein Pfad, keine Steuerzeichen), Pfad-Ausbruch und Symlinks verhindern, Zielordner anlegen und Schreibrecht prüfen, Mindest-Platz für Uploads (wie „Min Upload Space“).
     - **Migration:** bestehende Nummern-Dateien werden beim Update in die Bereichsordner umbenannt, mit Sicherung vorher, Probelauf mit Bericht und Rückweg. Fehlende Dateien werden als „offline“ markiert statt zu verschwinden.
     - Wartung wie „Pack File Bases“ in Mystic: Dateien auf der Platte prüfen, Größen aktualisieren, Fehlendes als offline markieren oder entfernen (nachts über den Scheduler).
   - **Etappe B: Mass-Upload wie bei Mystic.** ✅ gebaut (2026-12-16). Mystic durchsucht beim Lauf **alle Dateiordner** nach Dateien ohne Datenbankeintrag und übernimmt sie; der Sysop kopiert vorher alles in die Bereichsordner. Bei uns: Knopf in der GUI, Sysop-Menü, Kommandozeile und Zeitplan. Der jetzige Ordner `import/` (mit Unterordnern je Bereichskürzel) bleibt als Eingang erhalten. Optionen nach Mystic: Name des Uploaders, FILE_ID.DIZ lesen ja/nein, zu lange Namen umbenennen, Text bei fehlender Beschreibung („No Description“), **Ignorierliste** mit Masken (`files.bbs`, `*.readme`), Probelauf mit Vorschau („das würde importiert“).
   - **Etappe C: Indexdatei lesen (FILES.BBS und Verwandte).** ✅ gebaut (2026-12-16; `desc_start` entfällt, Folgezeilen werden an Einrückung oder Zeichen erkannt). Mystic liest eine Liste pro Ordner und passt sie über wenige Einstellungen an: Name der Indexdatei, Spalte der ersten Beschreibungszeile (`desc_first`; -1 = keine, 0 = direkt nach dem Namen), Zeichen und Spalte der Folgezeilen (`desc_char`, `desc_start`), Zeilenumbruch bei einzeiligen Listen (`desc_wrap`, 50 Zeichen), Größen/Beschreibungen vorhandener Dateien aktualisieren (`update_files`), Indexdatei danach löschen. Drei Formate, die Mystic als Beispiele nennt: (1) PCBoard u. a.: Beschreibung ab Spalte 34, Folgezeilen mit `|` in Spalte 32; (2) Beschreibung direkt nach dem Namen, Folgezeilen eingerückt ab Spalte 14; (3) GT Power: keine Beschreibung in der ersten Zeile, `|` in Spalte 3. Bei uns: diese drei als Vorlagen, dazu **automatische Erkennung** und ein Probelauf, damit der Sysop das Ergebnis vor dem Import sieht. Für `00index.txt` und ähnliche Namen habe ich keine Spezifikation gefunden; das Format ist je BBS-Software verschieden, deshalb per Einstellungen und Vorlage.
   - **Etappe D: weitere Beschreibungsquellen.** ✅ gebaut (2026-12-16; Indexdatei folgt mit C, TIC wie bisher beim Tossen). Reihenfolge je Datei, erste Treffer gewinnt (einstellbar): Beiwerk-Datei `<name>.desc` (haben wir), **FILE_ID.DIZ** im Archiv (haben wir für ZIP; traditionell höchstens 10 Zeilen à 45 Zeichen, Mystic erlaubt bis 99 Zeilen), **DESC.SDI** (eine Zeile, Wildcat/PCBoard), **DESCRIPT.ION** (4DOS/JPSoft: je Zeile Dateiname und Beschreibung, im selben Ordner; auch von Total Commander gelesen), Indexdatei (Etappe C), **TIC-Datei** (`Desc`/`LDesc`, haben wir), Archivkommentar, zuletzt Platzhalter. Zeichensatz CP437, Latin-1 oder UTF-8 erkennen, ANSI- und Steuerzeichen entfernen, Länge begrenzen.
   - **Etappe E: Archive entpacken und lesen.** ✅ gebaut (2026-12-16; ohne Packen und ohne Einzeldownload aus dem Archiv, der Editor ist ein Textfeld in den Einstellungen). Heute nur ZIP-Inhalt anzeigen. Geplant: ein **Archiver-Editor** wie bei Mystic (Archivtyp, Erkennung, Befehle zum Entpacken, Packen und Anzeigen), ZIP ohne Zusatzprogramm, RAR, 7z, ARJ, LZH, ZOO usw. über konfigurierte externe Programme. Verwendet für: FILE_ID.DIZ lesen, Inhalt anzeigen, **Sysop-Entpacken** in einen Ordner oder Bereich, optional einzelne Datei aus einem Archiv laden. Schutz: Entpacken nur in einen temporären Ordner, **Grenzen für Gesamtgröße, Dateianzahl und Kompressionsverhältnis** (Zip-Bombe), Pfade aus dem Archiv nie aus dem Zielordner herauslassen (Zip-Slip), nichts ausführen, externe Programme mit Zeitlimit und ohne Shell.
   - **Dazu aus Mystic übernehmbar (kleiner):** Sortieren der Dateiliste (Name, Größe, Datum, Downloads), **Validierungsstatus** (ungeprüft, fehlgeschlagen, offline; „sehen“ und „laden“ je nach Zugriffsausdruck, Auto-Validate), Standard-Upload-Bereich („Upload Base“), Dupe-Scan über alle Bereiche, Dateiliste als Datei erzeugen, **FTP-Spiegel** der Bereiche.
   - **Reihenfolge:** A, dann B und D (zusammen, weil sie dieselben Dateien lesen), dann C, zuletzt E. Etappe A verändert die Ablage für alle Dateien und ist die riskanteste; sie braucht einen Probelauf, Sicherung und Rückweg.

**Stand:** Texteditor, GUI-Überarbeitung, ANSI-Editor und die Dateibereiche (A bis E) sind erledigt. Offen sind die kleineren Mystic-Extras aus Punkt 4. Die Mystic-Lücken aus Abschnitt 9 bleiben daneben offen.

5. **Ereignisse** ✅ (0.60.0 bis 0.62.0): Uhrzeit, Takt, stündlich, Signale; eingebaute Aktionen; Bedienung in der Oberfläche.

### Stand 2026-12-22 (0.88.0)
Gebaut seit der letzten Fassung: Sysop-Chat mit Ruf-Fenster (auch im Backend), Bretter abonnieren, Bereich Sicherung mit zweitem Ziel, BBS-Liste als Lightbar, bearbeitbare Kopfbilder für alle einfachen Seiten. Idee, noch nicht gebaut: eine andere BBS aus der BBS-Liste anwählen (Menüaktion `telnet:host:port` gibt es schon; es fehlt die Taste `D` mit Schalter, Mindeststufe und Sperre interner Adressen).

## Quellen

- [Mystic BBS – Features](https://mysticbbs.com/features.html)
- [Mystic BBS – About](https://mysticbbs.com/about.html)
- [Mystic BBS – Screenshots/Themes](https://mysticbbs.com/screenshots.html)
- [Mystic BBS – Wikipedia](https://en.wikipedia.org/wiki/Mystic_BBS)
- [Mystic Wiki – Menus](https://wiki.mysticbbs.com/doku.php?id=menus)
- [Mystic Wiki – Menu Command Reference](https://wiki.mysticbbs.com/doku.php?id=menu_commands)
- [Mystic Wiki – Startseite/Inhaltsverzeichnis](https://wiki.mysticbbs.com/doku.php?id=start)
- [Door (bulletin board system)](https://www.wikipedia.org/wiki/BBS_door)
