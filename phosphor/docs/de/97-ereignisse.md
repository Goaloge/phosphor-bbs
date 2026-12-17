# Ereignisse: Programme zu festen Zeiten

Die BBS kann eigene Programme starten: jede Nacht ein Skript, stündlich einen Abruf oder den Tageslauf eines Spiels.

## Datei
`config/events.json`, bearbeiten in der Oberfläche unter Werkzeuge → Ereignisse:

```json
[
  {"name": "Nachtlauf", "at": "04:15", "command": ["{python}", "{dir}/skripte/nacht.py"]},
  {"name": "Wetter", "every": 60, "command": ["{python}", "{dir}/skripte/wetter.py"], "timeout": 60},
  {"name": "Wochenende", "at": "20:00", "days": [6, 7], "command": ["/usr/local/bin/turnier"]}
]
```

| Feld | Bedeutung |
|---|---|
| `name` | eindeutiger Name (Pflicht) |
| `command` | Argumentliste, keine Shell (Pflicht) |
| `at` | Uhrzeit `HH:MM` |
| `every` | Abstand in Minuten (1 bis 10080); entweder `at` oder `every` |
| `days` | Wochentage, 1 = Montag bis 7 = Sonntag |
| `timeout` | Höchstlaufzeit in Sekunden, Standard 300 |
| `enabled` | `false` schaltet den Eintrag ab |

Platzhalter im Befehl: `{python}` und `{dir}` (Ordner der Instanz).

## Verhalten
- Gestartet wird nur, solange die BBS läuft. Verpasste Zeiten werden **nicht** nachgeholt.
- Bei `every` kommt der erste Lauf nach einem vollen Abstand.
- Läuft ein Ereignis noch, wird es nicht ein zweites Mal gestartet.
- Nach Ablauf von `timeout` wird das Programm beendet.
- Das Ende der Ausgabe steht in `bbs.log`, Start und Ergebnis im Audit-Log.
- Änderungen an der Datei gelten ohne Neustart. Ist sie fehlerhaft, läuft **kein** Ereignis; die Meldung steht im Protokoll.

## Sicherheit
Die Programme laufen mit allen Rechten der BBS. Trage nur ein, was du selbst geprüft hast. Die Umgebung ist auf `PATH`, `LANG`, `HOME` und `PHOSPHOR_DIR` beschränkt.
