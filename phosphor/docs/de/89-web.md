# Web-Terminal und Dashboard

Aktivieren mit `"web_port": 8080` in `config/bbs.json` (Standard: aus). Gebunden wird an `web_host` (Standard `127.0.0.1`).

- `http://localhost:8080/` – Terminal im Browser. Der ANSI-Emulator ist selbst geschrieben (keine Fremdbibliothek, kein CDN), Farben, Lightbar, Chat und Doors funktionieren; die Schrift skaliert auf die Fensterbreite.
- `http://localhost:8080/admin` – Dashboard für Sysops (Stufe 200+, Anmeldung mit BBS-Konto): Statistik, Nodes mit „Kick“, Durchsage, Plugins, Benutzer sperren/entsperren. Alle Aktionen landen im Audit-Log.
- Für den Zugriff von außen **einen Reverse-Proxy mit TLS davorsetzen** (der WebSocket-Pfad ist `/ws`) oder `"web_tls": true` mit Zertifikat (`python3 -m phosphor cert`) und `web_host` anpassen. Das Dashboard verweigert Anmeldungen über unverschlüsselte Verbindungen von anderen Rechnern. Schreibende Aufrufe verlangen JSON und denselben Ursprung (gegen CSRF), der WebSocket prüft den Ursprung ebenfalls.
- Hinter einem Reverse-Proxy sehen alle Besucher die Adresse des Proxys; die Grenzen „Verbindungen pro IP“ und die IP-Sperre gelten dann gemeinsam.

## Homepage

Der Webserver kann unter `/` eine Homepage zeigen, das Terminal liegt dann unter `/terminal`. Einrichten in der Oberfläche unter **Aussehen → Homepage**: einschalten, Webport und Erreichbarkeit wählen, Texte eintragen, **Speichern**. Port und Adresse gelten nach einem Neustart, Inhalt und Aussehen sofort. Mit **Terminal in der Seite anzeigen** öffnet der Knopf das Terminal direkt auf der Homepage statt auf einer eigenen Seite. Verbunden wird erst beim Klick, damit reine Besucher keinen Platz belegen. Der Rahmen darum besteht aus den Theme-Bildern `term_top` und `term_bottom` (im ANSI-Editor änderbar).

**Inhalt:** Überschrift, Unterzeile, Begrüßung, Neuigkeiten, Adresse zum Anwählen und wahlweise Knopf zum Browser-Terminal, Telnet/SSH, neue Dateien, Zahlen, Oneliner (mit Namen, ab Werk aus). Dateien und Oneliner: Gezeigt werden nur Dateibereiche, die ein Gast sehen darf. Herunterladen geht über die Homepage nicht.

**Themes:** Jedes Theme kann ein Webdesign haben, in `themes/<Name>/web/`: `web.json` (Farben `bg`, `panel`, `text`, `accent`, `link`), `style.css` und `logo.png`. Die Seite „Homepage“ schreibt diese Dateien in deine Instanz. Als Kopfbild dient eine Anzeigedatei des Themes, etwa `banner.ans`.

Von außen erreichbar machst du die Seite erst mit TLS (siehe oben), sonst gehen Anmeldungen im Browser-Terminal unverschlüsselt über das Netz.

## Die Homepage ins Internet bringen

Im Heimnetz reicht `web_host` = `0.0.0.0`. Für das Internet sollte die Verbindung verschlüsselt sein (HTTPS), sonst sind Passwörter aus dem Browser-Terminal mitlesbar. Davor steht ein **Vermittler** (Reverse Proxy), der das Zertifikat besorgt und an die BBS weiterreicht. Du brauchst einen DDNS-Namen, im Beispiel `bbs.example.org`.

### Weg A: ohne NAS, mit Caddy auf dem Rechner der BBS

Setze `web_host` auf `127.0.0.1`. Installiere Caddy:

```bash
sudo apt install caddy
```

Ersetze den Inhalt von `/etc/caddy/Caddyfile` durch:

```
bbs.example.org {
    reverse_proxy 127.0.0.1:8080
}
```

```bash
sudo systemctl restart caddy
```

Im Router die Ports **80 und 443** (TCP) auf den Rechner der BBS freigeben. Caddy holt und erneuert das Zertifikat selbst. Alle Besucher erscheinen der BBS unter der Adresse dieses Rechners und gelten als verschlüsselt. Dann ist auch das Dashboard `/admin` von außen erreichbar: Brauchst du das nicht, setze `web_admin` auf `false`.

### Weg B: ein Synology-NAS ist schon da (belegt Port 80)

1. Einen zweiten Namen anlegen, etwa unter **Systemsteuerung → Externer Zugriff → DDNS** (`name.synology.me`).
2. **Systemsteuerung → Sicherheit → Zertifikat → Hinzufügen:** Zertifikat von Let's Encrypt für diesen Namen.
3. **Systemsteuerung → Anmeldeportal → Erweitert → Reverse Proxy → Erstellen:** Quelle HTTPS, dein Name, Port 443. Ziel HTTP, IP des BBS-Rechners, Port 8080.
4. Dort unter **Benutzerdefinierte Kopfzeile → Erstellen → WebSocket** wählen, sonst bleibt das Browser-Terminal leer.
5. Das Zertifikat unter **Zertifikat → Einstellungen** dem neuen Eintrag zuordnen.
6. Im Router Port **443** auf das NAS freigeben.

`web_host` bleibt `0.0.0.0`. Das Dashboard lehnt Anmeldungen über diesen Weg ab, du erreichst es im Heimnetz über die Steuer-Oberfläche.

### Weg C: eigenes Zertifikat ohne Vermittler

`tls_cert` und `tls_key` auf deine Dateien zeigen lassen und `web_tls` auf `true` setzen. Mit dem selbst erzeugten Zertifikat (`python3 -m phosphor cert`) warnt der Browser jeden Besucher.

Telnet (Passwörter im Klartext) und SSH sind davon unabhängig.
