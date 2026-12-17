# Gateways: NNTP und E-Mail

Alle drei Dienste sind standardmäßig aus. Der Domain-Name in `gateway_domain` bildet Adressen und Message-IDs (`handle@domain`, `<m123@domain>`).

**NNTP (Newsreader):** `"nntp_port": 1119` macht jeden Nachrichtenbereich zur Newsgruppe `bbs.<bereich>`, lesbar und beschreibbar mit Thunderbird, Pan, slrn & Co. Artikelnummer = Nachrichten-ID, Antworten werden über `References` verknüpft. Gelesen wird nach den Leserechten des Kontos, gepostet nach den Schreibrechten und dem Tageslimit. Der Absender ist immer das angemeldete Konto, nie der `From:`-Header. Mit Zertifikat und ohne `nntp_tls` geht auch `STARTTLS`.
- Anmeldung (`AUTHINFO USER/PASS`) nur über TLS (`"nntp_tls": true` mit Zertifikat aus `tls_cert`/`tls_key`) oder von dieser Maschine aus; sonst würden Passwörter im Klartext laufen. Fehlversuche zählen für die IP-Sperre.
- `"nntp_anonymous": true` erlaubt Lesen ohne Anmeldung (nur Bereiche mit Leselevel 0). Standard ist aus.
- Pro IP höchstens 5, insgesamt 40 Verbindungen; Zeilen über 4 KB und Artikel über 64 KB werden abgewiesen.

**SMTP-Empfang:** `"smtp_port": 2525` nimmt Mails an `handle@gateway_domain` in die private Post auf (Leerzeichen im Handle als Punkt, z. B. `max.mustermann@…`). Es werden nur Empfänger dieser Domain angenommen (kein offenes Relay), höchstens 5 Empfänger je Mail, `smtp_max_kb` Größe, 20 Mails pro Stunde und IP, 500 ungelesene Mails je Postfach. HTML-Mails werden zu Text, Steuerzeichen entfernt. Der Server spricht **kein STARTTLS und prüft kein SPF/DKIM**: für das Internet gehört ein Mail-Server (z. B. Postfix) davor, der an diesen Port weiterreicht. Port 25 braucht Root-Rechte, besser einen hohen Port.

**E-Mail senden:** Mit `relay_host`, `relay_port`, `relay_user`, `relay_password` und `relay_from` (Absenderadresse) dürfen Benutzer ab `email_level` im Nachrichtenmenü mit `[I]` Mails schicken, höchstens `email_daily` pro Tag. Absender ist die Relay-Adresse, `Reply-To` ist `handle@gateway_domain`. Das Relay-Passwort steht im Klartext in `config.json`; Datei schützen.
