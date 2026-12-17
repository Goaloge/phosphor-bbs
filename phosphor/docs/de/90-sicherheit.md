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

Dann `"ssh_port": 2222` setzen. Anmeldung mit BBS-Benutzername und Passwort: `ssh -p 2222 Sysop@localhost`. Der Benutzername `new` führt ohne Passwort zur Registrierung. Es gibt nur Terminal-Sitzungen, keine Befehle, kein Port-Forwarding und kein SFTP. Der Hostschlüssel wird beim ersten Start erzeugt (`config/ssh_host_key`). Fehlversuche zählen für die IP-Sperre mit. Dateiübertragungen (Ymodem/Xmodem) laufen auch über SSH.

Wer von außen erreichbar ist, sollte den Telnet-Port nur im lokalen Netz lassen.

## DNS-Sperrlisten

`dnsbl`, z. B. `zen.spamhaus.org`, mehrere durch Komma. Gelistete Adressen werden bei Telnet, TLS und SSH abgewiesen, nicht bei Web, FTP, Mail und BinkP. Geprüft werden nur öffentliche IPv4-Adressen, die Whitelist gewinnt. Antwortet die Liste nicht, wird durchgelassen. Jede Liste erfährt die Adressen deiner Anrufer; beachte ihre Nutzungsbedingungen.
