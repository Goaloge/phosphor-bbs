# Phosphor BBS

Eine **Mailbox (BBS) für Telnet, SSH und Browser** in reinem Python, inspiriert von Mystic BBS. Mit Nachrichtenbereichen, Dateien, Doors, FidoNet, Steuer-Oberfläche und eingebautem Handbuch, auf Deutsch und Englisch. Läuft ohne Pflicht-Abhängigkeiten ab Python 3.9, auch auf dem Raspberry Pi.

**[English version](README.en.md)** · Pakete unter [Releases](../../releases)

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
| Zugang | Telnet, Telnet über TLS, SSH (mit `asyncssh`), Terminal im Browser; UTF-8, CP437 oder ASCII |
| Homepage | eigene Startseite im Webserver mit Neuigkeiten, neuen Dateien und Zahlen, Webdesigns je Theme, in der Oberfläche einstellbar; dazu ein Sysop-Dashboard |
| Anrufer | Lightbar-Menüs und Hotkeys, Registrierung mit eigenen Fragen, Profil, Time Bank, Umfragen, One-Liner, Feiertagsbilder, Meldung neuer Dateien in Bretter, BBS-Liste (mit Anwählen), Antwortverfolgung beim Lesen, Top-Listen |
| Nachrichten | Bereiche, private Post, Vollbild-Editor mit Zitieren, Entwürfen und Rechtschreibprüfung, Suche, Offline-Mail (QWK/QWKE) |
| Dateien | Xmodem, Ymodem, Zmodem, Warteschlange, `FILE_ID.DIZ`, Massupload, Archive ansehen und entpacken, ANSI-Galerie, Ordner auf externen Platten |
| Chat | Räume, privat, Sysop-Chat mit geteiltem Bildschirm und Ruf-Banner, Zusehen und Übernehmen durch den Sysop |
| Doors | Drop-Files, eigene Programme, DOS-Spiele über DOSBox-X, Spieleserver per RLogin (z. B. DoorParty); mitgeliefert: die Mehrspieler-Spiele **Funkstille** und **Spurlos** |
| Netze | FidoNet (Echomail, Netmail, BinkP, Hub, AreaFix, FileFix, TIC, Nodelist), mehrere Netze nebeneinander, QWK-Netz |
| Dienste | NNTP, POP3, SMTP-Empfang, FTP (auch anonym), ausgehendes Telnet, zeitgesteuerte Ereignisse |
| Verwaltung | Steuer-Oberfläche im Browser, Sysop-Menü, Gruppen und Zugriffs-Ausdrücke, Ratios, Sicherung, Protokolle |
| Gestaltung | Theme-Verwaltung, eigene Sprachen, ANSI-Editor mit Lauftexten, Menü-Werkstatt |
| Erweiterungen | [Plugin-Schnittstelle](PLUGINS.md) mit Einrichtung in der Oberfläche |

## Neu in den letzten Versionen

- **Version 1.0**
- **Werbetext** in ausgewählte Bretter verteilen
- **RLogin-Doors** mit SSH-Tunnel, zum Beispiel für DoorParty
- **Hub-Listen** zeigen, was bestellt und eingerichtet ist
- **Steuer-Oberfläche auf Deutsch und Englisch**
- **Bretter abonnieren** direkt in der Brettliste
- **Sicherung** mit zweitem Ziel (USB, Netzlaufwerk, Cloud-Ordner) im Steuer-Fenster
- **Dateibeschreibungen aus Audio-Metadaten**, auch für ZIP
- **Info-Texte** beim Login, als Text oder ANSI, in der Oberfläche gepflegt
- **Eigenes Netz:** Aufnahmeanträge, Adressvergabe, Infopaket und Nodelist
- **Punktesystem** für Aktionen und **Aufstieg durch Nutzung** mit Rangtabelle, Startgruppen für neue Benutzer
- **Registrierung** mit Vor- und Nachname und anklickbaren Fragen
- **Homepage** mit Themes, dazu eine Anleitung für HTTPS mit und ohne NAS
- **Lauftexte**, im ANSI-Editor gesetzt oder im Text mit `|TK[Text]`
- **Plugin-API**: eigene Erweiterungen in Python schreiben, als ZIP installieren
- **Theme-Verwaltung** und **eigene Sprachen**
- **ESC** führt aus jedem Untermenü zurück, Plugin-Aktionen im Menü-Editor
- Externe Festplatten: Ordner direkt im Auswahlfenster freigeben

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
| **Einstellungen in Reitern** | |
| ![Einstellungen](docs/screenshots/11-einstellungen.png) | |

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

Ein Hobbyprojekt, seit Version 1.0 im echten Betrieb. Entwickelt und erprobt vor allem auf macOS und einem Raspberry Pi. **Windows und andere Linux-Systeme sind noch wenig erprobt**, ebenso das Zusammenspiel mit fremder FidoNet-Software. Fehlermeldungen sind willkommen.

## Dokumentation

- Handbuch (eingebaut): [Deutsch](phosphor/docs/de), [English](phosphor/docs/en)
- [Technische Übersicht](docs/README-technik.md)
- [Änderungen je Version](phosphor/docs/de/CHANGELOG.md)
- [Konzept](KONZEPT.md)

## Lizenz

[MIT](LICENSE). Du darfst die Software nutzen, ändern und weitergeben, ohne Gewähr.
