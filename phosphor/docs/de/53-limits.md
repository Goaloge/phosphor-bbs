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

## Limits pro Sicherheitsstufe (ab 0.39.0)

Statt eines Werts für alle legst du in der Oberfläche unter **„Benutzer & Bereiche“ → „Stufen“** fest, was jede Stufe darf, wie beim Security Level Editor von Mystic. Die Tabelle liegt in `config/levels.json` und gilt sofort, ohne Neustart. Gibt es die Datei nicht, ändert sich nichts.

Pro Zeile: **Ab Stufe**, Name und die Werte Minuten pro Tag, Download-MB pro Tag, Nachrichten pro Tag, **Anrufe pro Tag**, Ratio-Faktor, Start-Guthaben, größtes Time-Bank-Guthaben und Start-Menü. Für einen Benutzer gilt die Zeile mit der **höchsten Stufe, die höchstens so hoch ist wie seine eigene**. Ein leeres Feld heißt: Es gilt die allgemeine Einstellung (die Oberfläche zeigt sie grau an), `0` bedeutet unbegrenzt.

Die Reihenfolge der Vorrangs ist: **Benutzer** (Wert im Benutzerdatensatz) vor **Stufe** vor **allgemeine Einstellung**; Zuschläge von **Gruppen** kommen dazu. Sysops (200+) sind von allen Limits ausgenommen.

Beispiel: Neue Benutzer (Stufe 10) 30 Minuten und höchstens 2 Anrufe pro Tag, Mitglieder (ab 20) 120 Minuten, Stammgäste (ab 50) 240 Minuten und doppelter Upload-Faktor:

```json
[
  {"level": 10, "name": "Neu", "daily_minutes": 30, "calls_per_day": 2},
  {"level": 20, "name": "Mitglied", "daily_minutes": 120},
  {"level": 50, "name": "Stammgast", "daily_minutes": 240, "ratio_factor": 2}
]
```

Wer die Grenze für Anrufe erreicht hat, sieht beim nächsten Anruf eine Meldung und wird getrennt; der abgewiesene Anruf zählt nicht mit. Die Ablaufzeit nach der Probezeit bleibt eine allgemeine Einstellung (`new_user_expire_days`, `new_user_expire_to`). Ist die Datei fehlerhaft, wird sie ignoriert und die Oberfläche nennt den Grund.
