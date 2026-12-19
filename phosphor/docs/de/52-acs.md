# Zugriffs-Ausdrücke (ACS)

Neben Stufe und Gruppen kann jeder Zugriff an einen kurzen Ausdruck gebunden werden. Ein leerer Ausdruck erlaubt alle.

| Begriff | Bedeutung |
|---|---|
| `s20` | Stufe mindestens 20 |
| `g:vips` | Mitglied der Gruppe `vips` |
| `u:alice` | genau dieser Benutzer |
| `c5` / `a30` / `p3` | mindestens 5 Anrufe / Konto 30 Tage alt / 3 freigegebene Uploads |
| `h8-18` / `w1-5` | Uhrzeit (Stunde) / Wochentag (1=Mo bis 7=So), auch über Mitternacht (`h22-6`) |
| `l:de` | Sprache des Benutzers |
| `y` | die letzte Frage in einer Menü-Befehlskette wurde bejaht (nur dort, siehe Menü-Werkstatt) |

Verknüpfung: Leerzeichen oder `&` = UND, `|` = ODER, `!` = NICHT, Klammern gruppieren; UND bindet stärker als ODER. Beispiele: `s10 g:vips`, `g:vips | s100`, `!g:banned s10`, `(h8-18 w1-5) | s200`.
- **Wo:** Nachrichtenbereiche (lesen, schreiben), Dateibereiche (sehen, Download, Upload), Menüpunkte (`"acs"` in `menus.json`) und Doors (`"acs"` in `doors.json`). Die ACS gilt zusätzlich zu Stufe und Gruppen, auch bei QWK und NNTP. Sysop-Menü, Bereich bearbeiten: `[A]` ACS lesen, `[P]` schreiben (Nachrichten), `[W]` Download und `[U]` Upload (Dateien); `-` entfernt den Ausdruck.
- **Prüfwerkzeug:** Sysop-Menü `[A]` zeigt, was ein Ausdruck bedeutet und welche Benutzer ihn gerade erfüllen. Falsche Ausdrücke werden beim Speichern mit Fehlerposition abgelehnt.
- **Sicherheit:** Es wird nie Code ausgeführt, der Ausdruck wird nur gelesen und ausgewertet (Länge und Verschachtelung sind begrenzt). Ein ungültiger gespeicherter Ausdruck erlaubt niemanden außer Sysops (Stufe 200+), die ACS immer umgehen, damit sie sich nicht aussperren. Das Prüfwerkzeug zeigt deshalb auch Sysops nur, wenn sie den Ausdruck wirklich erfüllen.
- **Nicht dabei:** Ausdrücke für einzelne Chat-Räume, Plugins und Einstellungen pro Benutzer sowie Zeitbereiche mit Datum.
