# Phosphor und Mystic: wo steckt was

Diese Seite hilft, wenn du von Mystic kommst oder beide vergleichst. Links der Ort in Mystic, rechts der in Phosphor.

| Mystic | Phosphor |
|---|---|
| Configuration → General Settings | Oberfläche → Einstellungen (Name, Sysop, Start-Menü, Theme, Leerlauf, Rufzeiten) |
| Configuration → Login/Matrix Settings | Einstellungen → „Benutzer & Anmeldung“: `matrix_login`, `login_attempts`, `login_timeout`, `system_password` |
| Configuration → New User Settings 1 und 2, Optional Fields | Einstellungen → „Benutzer & Anmeldung“: `allow_new_users`, `new_user_level`, `reg_fields`, Probezeit |
| Configuration → User Password Policy | Einstellungen: `min_password`, `pw_require_*`, `pw_max_age_days` |
| Configuration → File Base / Message Base Settings | Einstellungen → „Dateien“ und „Limits & Ratios“; je Bereich unter **Bereiche** |
| Editors → Security Level Editor | **Stufen** (ab 0.39.0): Minuten, Downloads, Nachrichten, Anrufe pro Tag, Ratio, Time Bank, Start-Menü je Stufe |
| Editors → User Editor | **Benutzer** |
| Editors → Message / File Base Editor, Group Editor | **Bereiche** mit Ordnerbaum |
| Editors → Menu Editor, Theme/Prompt Editor | **Menüs**, **Texte** und Themes |
| Editors → Archive Editor | Einstellung `archivers` |
| Editors → Event Editor | Werkzeuge → **Ereignisse** (`events.json`) |
| Servers → Configure Servers | Einstellungen → „Zugänge“: ein Dienst ist an, wenn sein Port eingetragen ist (0 = aus); die Übersicht zeigt „Erreichbar unter“ |
| Servers → Edit IP Denylist / Allowlist | Werkzeuge → IP-Blacklist und Whitelist, dazu `dnsbl` |
| Servers → Edit Country Blocking | Einstellung `block_countries` (ab 0.38.0), Listen mit `phosphor countries` |
| Servers → Auto IP Ban | `conn_ban_count` und `conn_ban_window` (ab 0.38.0) für Verbindungen, `ban_after_fails` für Fehlversuche |
| Servers → Logging Options | Protokoll in der Oberfläche; Stufe, Größe und Anzahl der Dateien sind einstellbar (ab 0.41.0) |
| Networking → Echomail Addresses | `address` und `networks` in `ftn.json` (mehrere Netze mit eigener Adresse) |
| Networking → Echomail Nodes | `links` in `ftn.json` (Passwörter, Areafix, TIC, FREQ, Routing, Anruftakt) |
| Networking → Echomail Groups | `group` je Echo und `@GRUPPE` in `areafix_allow` |
| Other → ANSI Editor, Text Editor, View Log Files | **ANSI-Editor**, **Texte**, **Protokoll** |
| Other → Bad User Names / E-mails | Dateien `config/banned_names.txt` und `banned_emails.txt` (siehe „Anmeldung“) |

## Was Phosphor anders macht

- **Eine Oberfläche statt Terminal-Menüs:** Alles steht im Browser oder im App-Fenster, mit Prüfung vor dem Speichern.
- **Ein Ordner:** Die ganze BBS (Einstellungen, Datenbank, Dateien) liegt in einem Instanzordner und lässt sich mit einer Sicherung umziehen.
- **Dienste per Port:** Es gibt keine Tabelle mit Schaltern „Aktiv“; ein Dienst läuft, wenn sein Port gesetzt ist.
- **Stufen sind Zahlen:** Rechte hängen an Stufen, Gruppen und Zugriffs-Ausdrücken (`s20`, `g:vips`).

## Was Phosphor (noch) nicht hat

RLogin, FTP als Weg zu einer Gegenstelle, eigene Protokolle, IPv4/IPv6 je Dienst, Zugriffsflaggen, Anonym-Bereiche (Echtnamen verlangt Phosphor je Netz, nicht je einzelnem Bereich). Das ist bewusst klein gehalten und kann später kommen.
