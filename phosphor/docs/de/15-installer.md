# Installieren und die Steuer-Oberfläche starten

Für jedes System gibt es einen **Einrichtungsassistenten** und eine **Verknüpfung „Phosphor BBS“**, mit der du die
Steuer-Oberfläche per Doppelklick oder einem Befehl öffnest. Der Assistent fragt vor jedem Schritt; ein Passwort
gibst du nur selbst im Terminal ein.

## Einrichtungsassistent

Im entpackten Paket (Windows, macOS, Linux-Archiv):

| System | Doppelklick oder Aufruf |
|---|---|
| Windows | `Phosphor installieren.bat` |
| macOS | `Phosphor installieren.command` |
| Linux, Raspberry Pi (Archiv) | `./phosphor-installieren.sh` |
| Raspberry Pi, Debian, Ubuntu (.deb) | `phosphor setup` |

Der Assistent erledigt der Reihe nach:

1. **BBS anlegen:** Ordner wählen (Vorschlag `~/bbs`), Sysop-Konto und Passwort. Ist die BBS schon da, bleibt sie
   unverändert. Die mitgelieferten Spiele werden eingetragen.
2. **Zusatzpakete:** `pywebview` (eigenes Fenster unter Windows und Linux) und `asyncssh` (SSH für Anrufer), je nach
   Rückfrage. Wo `pip` gesperrt ist (Debian, Raspberry Pi OS, Ubuntu), nimmt er `apt`; auf einem Pi ohne Bildschirm bietet er `pywebview` gar nicht erst an.
3. **Verknüpfung „Phosphor BBS“:** Desktop und Startmenü (Windows), Desktop-Datei `Phosphor BBS.command` (macOS),
   Eintrag im Anwendungsmenü und auf dem Desktop (Linux, Raspberry Pi OS).
4. **Start beim Hochfahren (nur Linux):** auf Wunsch als systemd-Dienst `phosphor-bbs`. `sudo` fragt selbst nach dem
   Passwort. Stoppen mit `sudo systemctl stop phosphor-bbs`.
   Danach fragt er, ob die Steuer-Oberfläche den Dienst **starten, stoppen und neu starten** darf. Das legt die Datei
   `/etc/sudoers.d/phosphor-bbs` an, vor dem Einsetzen mit `visudo -cf` geprüft. Sie erlaubt ohne Passwort genau die
   drei Befehle `systemctl start|stop|restart phosphor-bbs`, sonst nichts. Ohne diese Regel erkennt die Oberfläche
   den Dienst trotzdem, kann ihn aber nicht steuern und nennt dann den Befehl für das Terminal.

Der Assistent lässt sich beliebig oft wiederholen. Mit `--dir ORDNER` fällt die Frage nach dem Ordner weg.

## Die Steuer-Oberfläche öffnen

Mit der Verknüpfung „Phosphor BBS“, oder im Terminal:

```
python3 -m phosphor app --dir ~/bbs
```

Unter macOS erscheint die App `Phosphor.app`, unter Windows und Linux ein eigenes Fenster (mit `pywebview`), sonst
der Browser. Mit dem .deb-Paket gibt es im Anwendungsmenü des Raspberry Pi OS (Desktop) den Eintrag „Phosphor BBS“;
beim ersten Aufruf startet er die Einrichtung.

## BBS auf einem anderen Rechner (Raspberry Pi ohne Bildschirm)

Läuft die BBS auf einem Pi, den du nur über das Netz bedienst, öffnest du seine Oberfläche **auf deinem Rechner**:

| System | Doppelklick oder Aufruf |
|---|---|
| Windows | `Phosphor Pi verbinden.bat` |
| macOS | `Phosphor Pi verbinden.command` |
| Linux | `./phosphor-pi-verbinden.sh` |
| überall | `python3 -m phosphor remote benutzer@adresse` |

Gefragt wird nach `benutzer@adresse` (zum Beispiel `pi@192.168.1.50`); die Eingabe wird gemerkt. Phosphor baut eine
SSH-Verbindung auf, startet auf dem Pi die Oberfläche und leitet sie durch einen **Tunnel** in deinen Browser. SSH
fragt selbst nach dem Passwort. Die Oberfläche bleibt auf dem Pi an `127.0.0.1` gebunden und wird **nicht ins Netz
gestellt**. Das Fenster mit der Verbindung muss offen bleiben; Beenden mit Strg-C. Auf dem Pi muss `phosphor`
installiert (.deb-Paket) und die BBS eingerichtet sein; SSH-Zugang bei Windows braucht den OpenSSH-Client
(Einstellungen, Apps, Optionale Features). Liegt die BBS nicht in `~/bbs`, nimm `--dir PFAD`.
