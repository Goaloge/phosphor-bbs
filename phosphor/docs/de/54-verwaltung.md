# Verwaltung im Sysop-Menü

Im Hauptmenü `S` → Sysop-Werkzeuge. Alles in der laufenden BBS, ohne Dateien zu editieren:

| Taste | Funktion |
|---|---|
| `U` | **Benutzerverwaltung**: Stufe ändern, sperren/entsperren (trennt sofort), Passwort zurücksetzen, Zeit- und Download-Limit pro Benutzer, „Löschen“ (Konto wird anonymisiert, Beiträge bleiben) |
| `M` / `F` | **Nachrichten- und Dateibereiche**: anlegen, umbenennen, Lese-/Schreib-/Download-/Uploadstufen, leere Bereiche löschen |
| `P` | Uploads freigeben |
| `N` | **Nodes**: wer ist wo, Benutzer trennen, Durchsage an alle (erscheint im nächsten Menü) |
| `C` | **Einstellungen** live ändern und speichern (Host, Port und externe Befehle bewusst nur per Datei) |
| `T` | **Statistik**: Laufzeit, Benutzer, Anrufe pro Tag, Nachrichten, Dateien, Datenbankgröße |
| `L` | **Logs** ansehen (BBS-Log und Audit-Log) |
| `B` | **Sicherung und Wartung** sofort ausführen |

Jede Verwaltungsaktion landet im Audit-Log `data/logs/audit.log`.
