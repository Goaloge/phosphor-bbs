# POP3, FTP, FileFix, QWK-Netz

Alles ist ab Werk **aus**. Passwörter werden nur über TLS oder von diesem Rechner aus angenommen; für Zugriff von außen erst `python3 -m phosphor cert`, dann TLS einschalten.

- **POP3** (`pop3_port`, `pop3_host`, `pop3_tls`): private Post mit einem Mailprogramm abholen. Gelöscht wird erst beim sauberen Abmelden.
- **FTP** (`ftp_port`, `ftp_host`, `ftp_tls` = implizites FTPS, `ftp_pasv_min/max` für die Firewall): `/<bereich>/<datei>` laden und hochladen, `/qwk/ID.QWK` und `ID.REP`. Rechte, Tageslimit, Ratio, Virenscan und Freigabe gelten wie am Telefon. Nur passiver Modus, kein Löschen oder Umbenennen.
- **FileFix** (FidoNet-Hub mit TIC): Link in `config/ftn.json` bekommt `"filefix_password"` und `"filefix_allow": ["UTIL*"]`. Netmail an `FileFix`, Passwort im Betreff, `+BEREICH`, `-BEREICH`, `%LIST`, `%QUERY`, `%HELP`. Bestellen erlaubt nur den Empfang, nicht das Einsenden.
- **QWK-Netz, Hub:** FTP einschalten, je Knoten ein Konto anlegen und unter `qwk_net_accounts` eintragen. Seine Beiträge erscheinen als `Name@Konto`. Private Post läuft nicht über das Netz.
- **QWK-Netz, Knoten:** `config/qwknet.json`, dann BBS neu starten oder `python3 -m phosphor qwk-poll`. `areas` ordnet die Konferenznummer des Hubs (Nummer in dessen `CONTROL.DAT`) einem eigenen Bereichskürzel zu:

```json
{"hubs": [{"id": "HUBID", "host": "hub.example.org", "port": 2121, "tls": true, "verify": true,
           "user": "mynode", "password": "…", "poll_minutes": 60, "areas": {"1": "general"}}]}
```

`verify: false` nur bei selbstsigniertem Zertifikat (dann ist der Hub nicht überprüft). Beim ersten Abfragen werden nur neue eigene Beiträge verschickt, nicht das Archiv. Die Datei enthält ein Passwort im Klartext.

## Anonymes FTP

Mit `ftp_anonymous` kann man sich als `anonymous` anmelden: nur herunterladen und nur aus Dateibereichen, deren Lese- und Ladestufe 0 ist (ohne Zugriffsausdruck). Ohne solche Bereiche ist nichts zu sehen. Limits und Ratio gelten dafür nicht, die Verbindungsgrenzen schon.

## STARTTLS

Ist ein Zertifikat vorhanden und `pop3_tls` aus, bietet der Server `STLS` an; danach ist die Anmeldung auch von außen erlaubt. NNTP bietet entsprechend `STARTTLS` (bei `nntp_tls` = aus).
