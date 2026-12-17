# Web-Terminal und Dashboard

Aktivieren mit `"web_port": 8080` in `config/bbs.json` (Standard: aus). Gebunden wird an `web_host` (Standard `127.0.0.1`).

- `http://localhost:8080/` – Terminal im Browser. Der ANSI-Emulator ist selbst geschrieben (keine Fremdbibliothek, kein CDN), Farben, Lightbar, Chat und Doors funktionieren; die Schrift skaliert auf die Fensterbreite.
- `http://localhost:8080/admin` – Dashboard für Sysops (Stufe 200+, Anmeldung mit BBS-Konto): Statistik, Nodes mit „Kick“, Durchsage, Plugins, Benutzer sperren/entsperren. Alle Aktionen landen im Audit-Log.
- Für den Zugriff von außen **einen Reverse-Proxy mit TLS davorsetzen** (der WebSocket-Pfad ist `/ws`) oder `"web_tls": true` mit Zertifikat (`python3 -m phosphor cert`) und `web_host` anpassen. Das Dashboard verweigert Anmeldungen über unverschlüsselte Verbindungen von anderen Rechnern. Schreibende Aufrufe verlangen JSON und denselben Ursprung (gegen CSRF), der WebSocket prüft den Ursprung ebenfalls.
- Hinter einem Reverse-Proxy sehen alle Besucher die Adresse des Proxys; die Grenzen „Verbindungen pro IP“ und die IP-Sperre gelten dann gemeinsam.
