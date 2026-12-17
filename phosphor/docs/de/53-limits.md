# Tageslimits

`daily_minutes` (Standard 120), `daily_download_mb` und `daily_messages` (Standard unbegrenzt) gelten pro Benutzer und Tag;
pro Benutzer lassen sie sich überschreiben (`0` = unbegrenzt). Sysops (Stufe 200+) sind ausgenommen. Fünf Minuten vor Ablauf gibt es eine Warnung.
Die Zeit wird beim Auflegen verbucht und am nächsten Menü geprüft; in einem langen Editor-Vorgang endet der Anruf erst, wenn der Benutzer ins Menü zurückkehrt.

## Die drei Limits

| Einstellung | Bedeutung | Standard |
|---|---|---|
| `daily_minutes` | Minuten pro Tag | 120 |
| `daily_download_mb` | Download-MB pro Tag | unbegrenzt |
| `daily_messages` | Nachrichten pro Tag | unbegrenzt |

## Ausnahmen und Zuschläge
- **Einzelner Benutzer:** Oberfläche → Benutzer. `0` heißt unbegrenzt.
- **Gruppe:** Zusatzminuten und Zusatz-MB addieren sich über alle Gruppen.
- **Time Bank:** Benutzer sparen ungenutzte Minuten bis `timebank_max_minutes` an.
- **Sysops** sind von allen Limits ausgenommen.

## Beispiel
Alle bekommen 60 Minuten, Stammgäste 30 mehr: `daily_minutes` 60, Gruppe `stammgast` mit 30 Zusatzminuten, Mitglieder eintragen.

## Ohne Leerlaufgrenze

Sysop-Menü, Benutzer bearbeiten, `N`: Dieser Benutzer wird nicht nach `idle_timeout` getrennt, sondern erst nach 24 Stunden ohne Eingabe. Gilt ab seiner nächsten Anmeldung. Er belegt so lange eine Leitung.
