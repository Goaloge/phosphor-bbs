# Phosphor BBS

Eine **Mailbox (BBS) für Telnet** in reinem Python, inspiriert von Mystic BBS. Mit Nachrichtenbereichen, Dateien, Doors, FidoNet, Steuer-Oberfläche und eingebautem Handbuch, auf Deutsch und Englisch. Läuft ohne Pflicht-Abhängigkeiten ab Python 3.9, auch auf dem Raspberry Pi.

*English: a classic telnet BBS written in pure Python (3.9+), with a German and English user interface and manual. Download a package from [Releases](../../releases) and run `python3 -m phosphor init`.*

![Hauptmenü](docs/screenshots/02-hauptmenue.png)

## Inhalt

- [Funktionen](#funktionen)
- [Bilder](#bilder)
- [Installation](#installation)
- [Erste Schritte](#erste-schritte)
- [Zusatzprogramme](#zusatzprogramme)
- [Sicherheit](#sicherheit)
- [Stand und Grenzen](#stand-und-grenzen)
- [Dokumentation](#dokumentation)
- [Lizenz](#lizenz)

## Funktionen

| Bereich | Was geht |
|---|---|
| Zugang | Telnet, Telnet über TLS, SSH (mit `asyncssh`), Web-Terminal; UTF-8, CP437 oder ASCII |
| Anrufer | Lightbar-Menüs und Hotkeys, Registrierung mit eigenen Fragen, Profil, Time Bank, Umfragen, One-Liner, BBS-Liste, Top-Listen |
| Nachrichten | Bereiche, private Post, Vollbild-Editor mit Zitieren, Entwürfen und Rechtschreibprüfung, Suche, Offline-Mail (QWK/QWKE) |
| Dateien | Xmodem, Ymodem, Zmodem, Warteschlange, `FILE_ID.DIZ`, Massupload, Archive ansehen und entpacken, ANSI-Galerie |
| Chat | Räume, privat, Sysop-Ruf, Zusehen und Übernehmen durch den Sysop |
| Doors | Drop-Files, eigene Programme, DOS-Spiele über DOSBox-X; mitgeliefert: die Mehrspieler-Spiele **Funkstille** und **Spurlos** |
| Netze | FidoNet (Echomail, Netmail, BinkP, Hub, AreaFix, TIC, Nodelist), QWK-Netz |
| Dienste | NNTP, POP3, SMTP-Empfang, FTP (auch anonym), ausgehendes Telnet |
| Verwaltung | Steuer-Oberfläche, Sysop-Menü, Gruppen und Zugriffs-Ausdrücke, Ratios, Sicherung, Protokolle |
| Gestaltung | Themes, ANSI-Editor, Menü-Werkstatt, Plugins |

## Bilder

| Anmeldung | Nachrichtenmenü |
|---|---|
| ![Anmeldung](docs/screenshots/01-login.png) | ![Nachrichtenmenü](docs/screenshots/03-nachrichtenmenue.png) |
| **Nachricht lesen** | **Vollbild-Editor** |
| ![Nachricht](docs/screenshots/04-nachricht.png) | ![Editor](docs/screenshots/05-editor.png) |
| **Dateibereich** | **Top-Listen** |
| ![Dateien](docs/screenshots/06-dateien.png) | ![Top-Listen](docs/screenshots/07-toplisten.png) |
| **Steuer-Oberfläche** | **ANSI-Editor** |
| ![Oberfläche](docs/screenshots/09-oberflaeche.png) | ![ANSI-Editor](docs/screenshots/10-ansi-editor.png) |

## Installation

Du brauchst **Python 3.9 oder neuer**. Lade das passende Paket unter [Releases](../../releases):

| System | Paket |
|---|---|
| Raspberry Pi OS, Debian, Ubuntu | `phosphor-bbs_VERSION_all.deb` |
| Andere Linux-Systeme | `phosphor-bbs-VERSION-linux.tar.gz` (auch als `…-linux.zip`) |
| macOS | `phosphor-bbs-VERSION-macos.zip` |
| Windows | `phosphor-bbs-VERSION-windows.zip` |

Für die Dateibereiche einer Mailbox gibt es alle Pakete auch als `.zip` mit `FILE_ID.DIZ` (das Debian-Paket als `phosphor-bbs-VERSION-debian.zip`); die Beschreibung steht dann beim Hochladen von selbst da.

### Raspberry Pi, Debian, Ubuntu

```bash
sudo apt install ./phosphor-bbs_*_all.deb
```

```bash
phosphor setup
```

Der Assistent legt die BBS an (Vorschlag `~/bbs`), bietet Zusatzpakete und den Start beim Hochfahren an und setzt „Phosphor BBS“ ins Anwendungsmenü. Läuft der Pi ohne Bildschirm, öffnest du seine Steuer-Oberfläche **auf deinem Rechner** mit `python3 -m phosphor remote pi@ADRESSE` (SSH-Tunnel) oder der Datei `Phosphor Pi verbinden`.

### macOS, Linux (Archiv), Windows

Entpacken und die Datei **`Phosphor installieren`** doppelklicken (`.bat` unter Windows, `.command` unter macOS, `phosphor-installieren.sh` unter Linux). Sie legt die BBS an und erzeugt die Verknüpfung „Phosphor BBS“ für die Steuer-Oberfläche. Ohne Doppelklick:

```bash
python3 -m phosphor setup
```

Unter Windows heißt der Befehl `py` statt `python3`. Die Steuer-Oberfläche startest du später mit der Verknüpfung oder per Doppelklick auf `Phosphor starten.command` (macOS), `Phosphor starten.bat` (Windows) bzw. `phosphor-gui.sh` (Linux). Einzelheiten: [Installieren und die Steuer-Oberfläche starten](phosphor/docs/de/15-installer.md).

### Docker

```bash
docker build -t phosphor-bbs .
```

## Erste Schritte

1. `setup` (oder `init`) fragt das Sysop-Passwort ab und legt die Instanz an.
2. `run` startet die BBS auf Port 2323.
3. Verbinde dich mit `telnet localhost 2323` oder einem Terminalprogramm wie SyncTERM.

Damit andere dich aus dem Internet erreichen: [Die BBS online stellen](phosphor/docs/de/98-online.md).

Alles Weitere steht im Handbuch: in der BBS mit `H`, in der Steuer-Oberfläche unter Hilfe, oder mit `python3 -m phosphor wiki`.

## Zusatzprogramme

Alle freiwillig:

| Programm | Wofür |
|---|---|
| `asyncssh` (Python) | SSH-Zugang |
| `lrzsz` | Zmodem |
| 7-Zip | ARJ, LHA, 7z, RAR (`python3 -m phosphor archivers` zeigt, was geht) |
| DOSBox-X | DOS-Doors |

Spiele und Fremdsoftware liegen nicht bei.

## Sicherheit

Klassisches Telnet ist **unverschlüsselt**, Passwörter laufen im Klartext. Für das Internet SSH oder TLS einschalten und die Seite „Sicherheit“ im Handbuch lesen.

## Stand und Grenzen

Ein Hobbyprojekt in Entwicklung. Entwickelt und erprobt auf macOS. **Windows, Linux und Raspberry Pi sind noch wenig erprobt**, ebenso das Zusammenspiel mit fremder FidoNet-Software. Fehlermeldungen sind willkommen.

## Dokumentation

- Handbuch (eingebaut): [Deutsch](phosphor/docs/de), [English](phosphor/docs/en)
- [Technische Übersicht](docs/README-technik.md)
- [Änderungen je Version](phosphor/docs/de/CHANGELOG.md)
- [Konzept](KONZEPT.md)

## Lizenz

[MIT](LICENSE). Du darfst die Software nutzen, ändern und weitergeben, ohne Gewähr.
