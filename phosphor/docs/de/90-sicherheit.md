# Verschlüsselung: TLS und SSH

## Verschlüsselung: TLS und SSH

Telnet ist unverschlüsselt. Für Betrieb im Internet gibt es zwei verschlüsselte Zugänge, beide in `config/bbs.json` einzuschalten (Standard: aus):

**Telnet über TLS** (für SyncTERM, NetRunner u. a.; kein Zusatzpaket nötig, braucht `openssl` nur zum Erzeugen des Zertifikats):

```bash
python3 -m phosphor cert --host meine-bbs.example.org
```

Danach `"tls_port": 2325` setzen und neu starten. Das Zertifikat ist selbstsigniert; wer ein echtes (z. B. Let's Encrypt) hat, trägt die Pfade in `tls_cert` und `tls_key` ein.

**SSH** (für jeden normalen SSH-Client; braucht `pip install asyncssh`, im Docker-Image enthalten):

```bash
pip install "asyncssh>=2.14"
```

Dann `"ssh_port": 2222` setzen. Anmeldung mit BBS-Benutzername und Passwort: `ssh -p 2222 Sysop@localhost`. Der Benutzername `new` führt ohne Passwort zur Registrierung. Die BBS bietet drei Hostschlüssel an (Ed25519, RSA und ECDSA, Dateien `ssh_host_key`, `ssh_host_key_rsa`, `ssh_host_key_ecdsa` im Ordner `config`) und zusätzlich CBC-Chiffren, damit auch ältere Terminalprogramme wie SyncTERM verbinden können; moderne Clients nehmen weiter das Beste. Es gibt nur Terminal-Sitzungen, keine Befehle, kein Port-Forwarding und kein SFTP. Die Hostschlüssel werden beim ersten Start erzeugt. Fehlversuche zählen für die IP-Sperre mit. Dateiübertragungen (Ymodem/Xmodem) laufen auch über SSH.

Wer von außen erreichbar ist, sollte den Telnet-Port nur im lokalen Netz lassen.

## DNS-Sperrlisten

`dnsbl`, z. B. `zen.spamhaus.org`, mehrere durch Komma. Gelistete Adressen werden bei Telnet, TLS und SSH abgewiesen, nicht bei Web, FTP, Mail und BinkP. Geprüft werden nur öffentliche IPv4-Adressen, die Whitelist gewinnt. Antwortet die Liste nicht, wird durchgelassen. Jede Liste erfährt die Adressen deiner Anrufer; beachte ihre Nutzungsbedingungen.

## Schutz vor Angriffen (ab 0.38.0)

Alle Einstellungen stehen in der Oberfläche unter Einstellungen → „Benutzer & Anmeldung“. Sie gelten nach einem Neustart der BBS und sind **standardmäßig aus**, damit sich nichts ändert, bis du es willst.

**Sperre nach zu vielen Verbindungen** (`conn_ban_count`, `conn_ban_window`): Verbindet eine Adresse öfter als erlaubt innerhalb weniger Sekunden, wird sie für `ban_minutes` gesperrt, auch ohne Anmeldeversuch. Das fängt Programme, die nur anklopfen und auflegen. Mystic-Vorgabe ist 4 in 120 Sekunden. Die Whitelist ist ausgenommen, ebenso Verbindungen vom BBS-Rechner selbst (`127.0.0.1`); der lokale Login zählt nicht. Leitest du Anrufer über ein Programm auf demselben Rechner weiter, begrenze sie dort.

**Zeit bis zur Anmeldung** (`login_timeout`): Wer nach so vielen Sekunden nicht angemeldet ist, wird getrennt. Die Registrierung zählt mit, wähle also 120 bis 300 Sekunden. Das verhindert, dass jemand eine Leitung belegt, ohne etwas zu tun.

**Länder sperren** (`block_countries`): Länderkürzel wie `RU, CN`. Die Adressbereiche je Land liegen in `config/countries/` (`ru.zone` für IPv4, `ru.v6.zone` für IPv6, ein Bereich pro Zeile). Phosphor liefert sie nicht mit und lädt sie nicht selbst. Du holst sie mit einem Befehl, der frei verfügbare Listen von ipdeny.com lädt:

```bash
python3 -m phosphor countries ru cn --dir ~/bbs
```

Fehlt die Liste eines eingetragenen Landes, warnt die Übersicht, und das Land sperrt noch nichts. Wer über ein VPN oder einen Proxy kommt, erscheint aus einem anderen Land: Das ist eine Hürde, keine Mauer. Gesperrte Anrufer werden bei Telnet, TLS und SSH abgewiesen, nicht bei Web, FTP und Mail.

**Text für gesperrte Anrufer:** Legst du `config/blocked.txt` an (reiner Text, ANSI erlaubt, bis 4 KB), sehen gesperrte Anrufer diesen Text statt der Standardmeldung, zum Beispiel mit deiner Kontaktadresse. Er gilt für die Blacklist, Sperren, Länder und die Verbindungssperre.

**Programm bei IP-Sperre** (`ban_command`): Bei jeder neuen Sperre startet Phosphor ein Programm, ohne Shell; `{ip}` wird durch die Adresse ersetzt. So landet die Adresse auch in der Firewall des Rechners. Beispiel für Linux/Raspberry Pi mit `iptables`:

```
sudo iptables -I INPUT -s {ip} -j DROP
```

Damit `sudo` ohne Passwort fragen zu können, braucht der BBS-Benutzer eine Regel für genau diesen Befehl (`sudo visudo -f /etc/sudoers.d/phosphor-ban`):

```
tb-303 ALL=(root) NOPASSWD: /usr/sbin/iptables -I INPUT -s * -j DROP
```

(Ersetze `tb-303` durch den Benutzer, unter dem die BBS läuft.) Die Sperre in der Firewall endet erst nach einem Neustart des Rechners oder von Hand mit `sudo iptables -D INPUT -s <Adresse> -j DROP`; die in der BBS endet nach `ban_minutes`. Das Programm wird nur mit echten IP-Adressen gestartet, eine Zeichenkette aus dem Netz kann nichts einschleusen.
