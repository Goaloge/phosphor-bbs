# Bereinigung, Konto-Ablauf, IP-Listen

**Bereinigung** (täglich um `purge_time`, Standard 04:30, leer = aus; sofort mit `python3 -m phosphor purge`, im Sysop-Menü `S` → `B` → `P` oder in der GUI unter „Werkzeuge“):
- **Nachrichten:** Pro Bereich lassen sich Höchstzahl und Höchstalter festlegen (Sysop-Menü, Bereich bearbeiten: `M` und `E`, oder in der GUI). Der Wert 0 nimmt den Standard `msg_max_messages` / `msg_max_age_days`, und 0 ist dort unbegrenzt. Es bleiben immer die neuesten Nachrichten. Als gelöscht markierte Nachrichten verschwinden nach 7 Tagen. Nachrichten, die noch nicht an FidoNet gesendet wurden, bleiben immer.
- **Inaktive Konten:** Mit `purge_inactive_days` > 0 werden Konten ohne Anruf in dieser Zeit gelöscht (anonymisiert wie beim Löschen durch den Sysop, Beiträge bleiben). Nur Stufen unter `purge_inactive_below_level` (Standard 100) und nie Sysops, Systemkonten oder gerade angemeldete Benutzer.
- **Ablauf:** Ein Konto kann am Stichtag ablaufen (Sysop-Menü Benutzer bearbeiten: `V`, oder GUI). Dann sinkt die Stufe auf `expire_to` (Standard 1) und der Ablauf wird gelöscht. Es greift beim nächsten Anruf, bei der Bereinigung und bei laufenden Anrufern innerhalb weniger Sekunden. Mit `new_user_expire_days` > 0 bekommen neue Konten automatisch eine Probezeit (danach `new_user_expire_to`).

**IP-Listen** (`config/ip_blacklist.txt` und `config/ip_whitelist.txt`, eine Adresse oder ein Netz pro Zeile, `#` beginnt einen Kommentar; IPv4 und IPv6, CIDR wie `198.51.100.0/24`):
- Die **Blacklist** weist die Verbindung bei Telnet, TLS, SSH, Web, NNTP, SMTP und BinkP sofort ab.
- Die **Whitelist** gewinnt gegen die Blacklist und befreit außerdem von der automatischen Sperre und der Grenze `max_per_ip`. Trage dort deine eigenen Adressen ein.
- Bearbeiten im Sysop-Menü (`S` → `I`: Eintrag hinzufügen und entfernen, verbundene Anrufer der gesperrten Adresse werden getrennt), in der GUI unter „Werkzeuge“ oder direkt in den Dateien. Die BBS liest sie alle paar Sekunden neu und überspringt ungültige Zeilen mit einer Warnung im Log.
- Ganze Länder sperrst du mit der Einstellung `block_countries` (siehe „Sicherheit und Verschlüsselung“). Eigene Listen aus CIDR-Netzen kannst du auch in die Blacklist kopieren, sie verträgt etliche Zehntausend Zeilen.
