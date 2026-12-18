# Die BBS online stellen

Diese Seite führt Schritt für Schritt dahin, dass andere Menschen deine Mailbox aus dem Internet erreichen.

## Welcher Weg passt

| Weg | Gut, wenn | Zu beachten |
|---|---|---|
| Zu Hause (Raspberry Pi, alter Rechner) | du die Hardware selbst haben willst | Router einstellen; geht nicht bei jedem Anschluss |
| Gemieteter Server (VPS) | die BBS immer erreichbar sein soll | kostet monatlich; du pflegst einen Linux-Server |
| Nur für Bekannte (VPN) | nur ein kleiner Kreis hinein soll | jeder braucht die VPN-Software; nichts ist öffentlich |

DOS-Doors brauchen DOSBox-X auf dem Rechner, auf dem die BBS läuft. Prüfe vorher, ob es dafür auf deinem Server eine passende Fassung gibt.

## 1. Vor dem Öffnen absichern

Erledige das, **bevor** ein Port offen ist:

1. **Sysop-Passwort** lang und einmalig: `python3 -m phosphor passwd Sysop`
2. **Anmeldeversuche begrenzen:** `ban_after_fails` und `ban_minutes` (Standard 8 Versuche, 15 Minuten), `max_per_ip` (Standard 3).
3. **Neue Benutzer:** `allow_new_users` an oder aus. Zum Anfang hilft `newuser_password` (nur Eingeladene) oder `email_verify` (braucht ein Mail-Relay).
4. **Uploads prüfen:** `upload_approval` an lassen, optional `scan_command` mit einem Virenscanner.
5. **Rechte:** `new_user_level` niedrig halten und prüfen, welche Doors und Bereiche diese Stufe sieht.
6. **Sicherung:** `backup_time` eingeschaltet lassen und Sicherungen gelegentlich auf einen anderen Datenträger kopieren.

Einstellungen änderst du in der Steuer-Oberfläche oder in `config/bbs.json`. Danach die BBS neu starten.

## 2. Verschlüsselung einschalten

Telnet überträgt **Passwörter im Klartext**. Biete im Internet zusätzlich SSH oder Telnet über TLS an.

SSH (Raspberry Pi OS, Debian, Ubuntu):

```bash
sudo apt install python3-asyncssh
```

Dann `"ssh_port": 2222` eintragen. Anrufer verbinden sich mit `ssh -p 2222 name@deine-adresse`; der Name `new` führt zur Registrierung.

Telnet über TLS:

```bash
phosphor cert --host meine-bbs.example.org --dir ~/bbs
```

Dann `"tls_port": 2325` eintragen. Mit dem Archiv-Paket heißt der Befehl `python3 -m phosphor` statt `phosphor`.

## 3. Dauerhaft laufen lassen

### Raspberry Pi und Linux (systemd)

Der Einrichtungsassistent (`phosphor setup`) erledigt das für dich und nennt den Dienst `phosphor-bbs`. Von Hand legst du die Datei `/etc/systemd/system/phosphor.service` an. Ersetze `pi` durch deinen Benutzernamen:

```
[Unit]
Description=Phosphor BBS
After=network-online.target
Wants=network-online.target

[Service]
User=pi
ExecStart=/usr/bin/phosphor run --dir /home/pi/bbs
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
```

```bash
sudo systemctl enable --now phosphor
```

Zustand und Meldungen:

```bash
systemctl status phosphor
```

```bash
journalctl -u phosphor -f
```

Beim Archiv-Paket setzt du `WorkingDirectory=` auf den entpackten Ordner und `ExecStart=/usr/bin/python3 -m phosphor run --dir /home/pi/bbs`.

### macOS

Ruhezustand in den Systemeinstellungen abschalten oder die BBS so starten:

```bash
caffeinate -s python3 -m phosphor run --dir instance
```

Nach einem Neustart musst du sie erneut starten.

### Windows

In der Aufgabenplanung eine Aufgabe „Beim Start des Computers“ anlegen: Programm `py`, Argumente `-m phosphor run --dir instance`, „Starten in“ der entpackte Ordner. Den Ruhezustand abschalten und in der Windows-Firewall den Zugriff für Python erlauben.

## 4a. Zu Hause: den Router einstellen

**Feste Adresse im Heimnetz.** Gib dem BBS-Rechner im Router immer dieselbe IP-Adresse (oft „DHCP-Reservierung“ genannt), zum Beispiel `192.168.178.50`.

**Test im Heimnetz.** Von einem anderen Gerät:

```bash
telnet 192.168.178.50 2323
```

**Portfreigabe.** Im Router (bei der FRITZ!Box unter Internet → Freigaben → Portfreigaben) nur diese Ports auf den BBS-Rechner leiten:

| Von außen | Im Heimnetz | Wofür |
|---|---|---|
| 23 oder 2323 | 2323 | Telnet |
| 2222 | 2222 | SSH |
| 2325 | 2325 | Telnet über TLS |

Port 23 ist der übliche Telnet-Port und wird besonders oft von automatischen Angriffen probiert. Mit 2323 hast du weniger davon.

**Die Steuer-Oberfläche nie freigeben.** Sie ist nur für den eigenen Rechner gedacht.

## Geht das bei deinem Anschluss?

Vergleiche die IPv4-Adresse, die der Router als „Internetadresse“ anzeigt, mit der Adresse, die eine Seite wie „Wie ist meine IP“ anzeigt. Sind sie verschieden, oder beginnt die Router-Adresse mit `100.64` bis `100.127`, teilst du dir die Adresse mit anderen (**CGNAT** oder **DS-Lite**, häufig bei Kabel und Glasfaser). Dann bleibt eine Portfreigabe für IPv4 wirkungslos. Möglichkeiten:

- beim Anbieter eine eigene öffentliche IPv4-Adresse erfragen
- einen gemieteten Server nutzen (siehe 4b)
- einen Tunnel-Dienst verwenden, der rohe TCP-Verbindungen weiterleitet

Mit dem Standard `"host": "0.0.0.0"` hört die BBS nur auf IPv4.

## 4b. Gemieteter Server (VPS)

Ein kleiner Server mit Debian oder Ubuntu genügt.

```bash
sudo apt install ./phosphor-bbs_*_all.deb
```

```bash
phosphor init --dir ~/bbs
```

Den Dienst wie in Schritt 3 einrichten. Dann die Firewall, **SSH zur Verwaltung zuerst erlauben**, sonst sperrst du dich aus:

```bash
sudo ufw allow OpenSSH
```

```bash
sudo ufw allow 2323/tcp
```

```bash
sudo ufw allow 2222/tcp
```

```bash
sudo ufw enable
```

Die Oberfläche auf einem Server erreichst du über einen SSH-Tunnel, nicht über einen offenen Port.

## 5. Ein Name statt einer Zahl

Zu Hause ändert sich deine Internetadresse regelmäßig. Ein **DynDNS-Dienst** gibt ihr einen festen Namen; viele Router aktualisieren ihn selbst (FRITZ!Box: Internet → Freigaben → DynDNS, oder MyFRITZ!). Mit eigener Domain legst du beim Anbieter einen A-Eintrag auf deinen Server.

## 6. Von außen testen

Teste **nicht** aus dem eigenen WLAN, viele Router leiten dort anders. Nimm das Handy im Mobilfunknetz oder bitte jemanden:

```bash
telnet meine-bbs.example.org 2323
```

| Was passiert | Ursache meist |
|---|---|
| Zeitüberschreitung | Portfreigabe oder Firewall fehlt, oder CGNAT |
| „Connection refused“ | BBS läuft nicht oder falscher Port |
| zu Hause geht es, außen nicht | Freigabe zeigt auf die falsche interne Adresse |
| Zeichensalat | im Terminal CP437 oder UTF-8 umstellen |

## 7. Web-Terminal (Zugang per Browser)

`"web_port": 8080` schaltet es ein; es hört zunächst nur auf dem eigenen Rechner. Für den Zugang von außen gehört ein Reverse-Proxy mit echtem HTTPS-Zertifikat davor. Näheres auf der Seite „Web-Terminal und Dashboard“. Gib den Web-Port nicht unverschlüsselt frei.

## 8. Bekannt machen

- Adresse, Port und Zugangsarten in Mailbox-Listen eintragen, etwa beim Telnet BBS Guide
- in Foren und Gruppen für Retro-Rechner vorstellen
- SyncTERM oder NetRunner als Terminalprogramm empfehlen

## 9. Im Betrieb

- ab und zu das Protokoll ansehen (Steuer-Oberfläche → Protokoll)
- Störer sperren; Adressen stehen in `config/ip_blacklist.txt`
- optional `dnsbl` setzen
- neue Versionen einspielen (Seite „Aktualisieren“), vorher sichern

## Rechtliches

Wer eine öffentliche Mailbox betreibt, speichert Daten anderer Menschen und ist für angebotene Dateien verantwortlich. In Deutschland können Impressum und Datenschutzhinweise nötig sein. Biete nur Dateien und Spiele an, die du weitergeben darfst. Dies ist keine Rechtsberatung.
