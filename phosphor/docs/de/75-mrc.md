# MRC-Chat mit uMRC

Seit 0.53.0 kann eine Door ein **Socket-Handle** bekommen (`"socket": true`, siehe Doors einrichten). Damit läuft **uMRC**
(codefenix-dev/uMRC, MIT-Lizenz): der Client für das **Multi-Relay-Chat-Netz (MRC)**, in dem Hunderte Mailboxen in gemeinsamen
Räumen schreiben. uMRC besteht aus zwei Programmen:

- `umrc-bridge` hält **eine** dauerhafte, verschlüsselte Verbindung zum MRC-Server (Standard `na-multi.relaychat.net`, Port 5001).
  Es muss immer laufen, sonst startet der Chat nicht. Der Server verträgt nur eine Verbindung je Mailbox.
- `umrc-client` ist die Door, die der Anrufer startet. Sie spricht über einen Port auf dem eigenen Rechner mit der Bridge.

Ports 5000/5001 **nicht** im Router freigeben: Die Bridge ruft nur hinaus.

## Einrichten (Raspberry Pi, Linux arm64)

1. Ordner anlegen und das Paket von `https://github.com/codefenix-dev/uMRC/releases` laden (`umrc-109-linux-arm64.tar.gz`),
   zum Beispiel nach `~/bbs/doors/umrc` entpacken.
2. Angaben der Mailbox eintragen: `./setup` (Taste 1). Server, Verschlüsselung und Port mit Enter übernehmen, danach BBS-Name,
   Software (zum Beispiel „Phosphor BBS“), Telnet-Adresse mit Port, Sysop-Name und Kurzbeschreibung. Diese Angaben sieht jeder im
   Chat in der Liste der Mailboxen. Sie stehen in `mrc.cfg`.
3. Bridge als Dienst einrichten (`/etc/systemd/system/umrc-bridge.service`, `WorkingDirectory` = uMRC-Ordner, `ExecStart` =
   `umrc-bridge`, `Restart=always`) und mit `sudo systemctl enable --now umrc-bridge` starten. Nach einer Änderung an `mrc.cfg`
   den Dienst neu starten. Läuft er, steht in `mrcstats.dat` eine Zeile mit Mailboxen, Räumen und Benutzern.
4. Door in `config/doors.json` eintragen (oder im Panel unter Doors):

```json
{"key": "C", "name": "MRC Chat (Multi-Relay Chat)", "level": 10, "socket": true, "encoding": "cp437",
 "command": ["/home/pi/bbs/doors/umrc/umrc-client", "-D", "{door32}"], "cwd": "/home/pi/bbs/doors/umrc", "max_minutes": 120}
```

`cwd` muss der uMRC-Ordner sein, sonst meldet der Client „Invalid config. Run setup“. Beim ersten Start fragt uMRC jeden
Anrufer nach seinem Chat-Namen und einigen Einstellungen (Ordner `userdata/`).

## Adressen im MRC-Verzeichnis
Was du bei `setup` für Telnet und SSH einträgst, zeigt anderen Anrufern den Weg zu deiner BBS. Schreibe den Namen genau so, wie er im Internet auflöst (zum Beispiel `…ddns.net`, nicht `…ddns.org`) und mit dem passenden Port (Telnet 2323, SSH 2222). Prüfe ihn vorher mit `dig +short A dein.name`. Die Felder kommen der Reihe nach: Name, Plattform, Web, Telnet, SSH, Sysop, Beschreibung. Eine zu viel oder zu wenig gesetzte Eingabe verschiebt alle folgenden; die Zusammenfassung am Ende von `setup` zeigt, was gespeichert wurde. Nach einer Änderung die Bridge neu starten (`sudo systemctl restart umrc-bridge`).

## Im Hauptmenü statt in der Spieleliste

Chat gehört nicht zu den Spielen. Darum das Door **ausblenden** und stattdessen einen Menüpunkt anlegen:

1. In `config/doors.json` beim Door `"hidden": true` setzen (im Panel: Doors, „im Menü zeigen“ abschalten). Die Spieleliste zeigt es dann nicht mehr.
2. Im Panel unter **Menüs** das Hauptmenü öffnen, einen neuen Punkt anlegen (zum Beispiel Taste `C`, Text „MRC Chat“) und bei „Aktion“ über **Aktion wählen …** die Aktion `door` mit dem Parameter `C` (Kennung des Doors) eintragen. Von Hand: `door:C`.

Ein ausgeblendetes Door lässt sich so trotzdem starten. Stufe und Gruppen des Doors gelten weiter.

## Fehlersuche

- **Door endet sofort mit Code 1:** Das fertige Linux-Programm ist gegen eine sehr neue Systembibliothek gebaut (`GLIBC_2.42`).
  Auf Raspberry Pi OS (Debian 13, glibc 2.41) lässt es sich dann nicht starten. Abhilfe: den Client aus dem Quelltext bauen (kein
  `sudo` nötig, nur `build-essential`): Quelltext der Version laden, in `umrc-client/` ausführen
  `cc main.c func.c ../common/common.c -o umrc-client -pthread -L ../lib/odoors/linux-arm64 -lODoors` und das Ergebnis an die
  Stelle des mitgelieferten `umrc-client` kopieren. Die Bridge braucht für den eigenen Bau `libssl-dev`, lief hier aber
  unverändert.
- **„Unable to read door information (drop) file“:** uMRC erkennt das Format am Dateinamen. Phosphor übergibt `DOOR32.SYS`.
- **Chat startet nicht, Bridge offline:** `systemctl status umrc-bridge` und `journalctl -u umrc-bridge` ansehen. Nur eine
  Bridge je Mailbox, kein zweiter MRC-Client aus einer anderen Software starten.
