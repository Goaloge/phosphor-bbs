# Ereignisse: Aktionen und Programme zu festen Zeiten

Ein **Ereignis** lässt die BBS etwas von selbst tun: eine eingebaute Aktion (zum Beispiel Sicherung oder Uplinks abrufen) oder ein eigenes Programm, zu einer Uhrzeit, in festem Takt oder auf ein Signal hin.

## In der Oberfläche (ab 0.60.0)
Unter Werkzeuge → **Ereignisse** steht eine Liste mit Name, Zeitpunkt, Aktion und **letztem Lauf mit Ergebnis**. „Jetzt“ startet ein Ereignis sofort (auch ein abgeschaltetes, aber nie doppelt zugleich), dazu „Abschalten“ und „Löschen“. Neue Ereignisse legst du im Formular darunter an.

Die Spalte **Nächster Lauf** zählt herunter und nennt Tag und Uhrzeit; **Was passiert** erklärt jede Aktion bzw. zeigt dein Programm. Die Zeiten berechnet die laufende BBS (sie schaut alle 20 Sekunden nach, so lange kann ein Start nach Ablauf dauern).

**Eingebaute Aktionen** (ohne eigenes Programm, `"action"` statt `command`): `backup` (Sicherung), `cleanup` (Wartung), `purge` (Bereinigung), `massupload` (Mass-Upload), `poll` (Uplinks abrufen; mit `"address": "2:240/8001"` nur eine Gegenstelle). Beispiel: `{"name": "Poll nachts", "action": "poll", "every": 30}`. Die festen Uhrzeiten in den Einstellungen für Sicherung, Wartung, Bereinigung und Mass-Upload gelten weiter; trage eine Aufgabe nicht an beiden Stellen ein, wenn sie nur einmal laufen soll.

## Signale (Semaphoren, ab 0.61.0)
Statt Uhrzeit oder Takt kann ein Ereignis auf ein **Signal** warten (`"semaphore"`): eine Datei in `data/semaphores`. Liegt sie da, startet das Ereignis innerhalb von 20 Sekunden und die Datei wird gelöscht. Beispiel: eigene Beiträge sofort verschicken mit `{"name": "Post raus", "action": "poll", "semaphore": "message.new|mail.new"}`.

| Signal der BBS | Wird gesetzt, wenn … |
|---|---|
| `message.new` | ein Anrufer eine öffentliche Nachricht schreibt |
| `mail.new` | ein Anrufer eine private Mail oder Netmail schreibt |
| `mail.in` | beim Einlesen Pakete eines Uplinks angekommen sind |
| `upload.new` | eine Datei hochgeladen wird |
| `user.new` | sich ein neuer Benutzer anmeldet |

Die BBS setzt ein Signal nur, wenn ein aktives Ereignis darauf wartet. **Eigene Signale** legt ein Skript als Datei in `data/semaphores` an, oder ein Menüpunkt mit `semaphore:name`. Verknüpfen: `|` (oder), `&` (und), `!` (nicht), Klammern, z. B. `(mail.in|netmail.da)!sperre`. Gelöscht werden nur die nicht verneinten Dateien. Läuft das Ereignis noch, bleibt die Datei liegen und löst danach erneut aus.

## Weitere Möglichkeiten (ab 0.62.0)
- **Stündlich:** `"hourly": 15` startet jede Stunde zur Minute 15.
- **Mehrere Programme nacheinander:** `"command": [["{python}", "a.py"], ["{python}", "b.py"]]`, im Formular mit `|` getrennt. Beim ersten Fehlschlag ist Schluss; `timeout` gilt je Programm.
- **Verpasste Läufe nachholen:** `"catch_up": true` bei `at` oder `hourly`. War die BBS zum Termin aus, läuft das Ereignis einmal kurz nach dem Start.
- **Durchsage** (`"action": "notice", "text": "…"`): erscheint bei allen Anrufern beim nächsten Menü.
- **Warnen und abmelden** (`"action": "logoff", "warn": 5`): zum Termin bekommen alle die Warnung, `warn` Minuten später werden sie getrennt. Sysops (Stufe ab 200) bleiben. Neue Anrufe werden dabei nicht gesperrt.
- **AreaFix / FileFix** (`"action": "areafix", "address": "2:240/8001"`): legt eine Anfrage nach der Liste (`%LIST`) in den Ausgang.
- **Fehlschläge** meldet die Übersicht der Oberfläche unter „Aufmerksamkeit“.
- **Signal löschen:** Menüpunkt `semaphore:-name`.

## Textdatei posten (ab 0.63.0)
`{"name": "Regeln", "action": "post", "area": "Allgemein", "file": "regeln.txt", "subject": "Unsere Regeln", "at": "09:00", "days": [1]}` schreibt `textfiles/regeln.txt` als Nachricht des Sysops in das Brett (Name oder Echotag). Bei Echobrettern geht sie mit raus.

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
| `command` | eigenes Programm als Argumentliste, keine Shell; entweder `command` oder `action` |
| `action` | eingebaute Aktion: `backup`, `cleanup`, `purge`, `massupload`, `poll`, `areafix`, `filefix`, `notice`, `logoff` |
| `address` | nur bei `poll`: eine Gegenstelle, leer = alle |
| `at` | Uhrzeit `HH:MM` |
| `every` | Abstand in Minuten (1 bis 10080) |
| `hourly` | Minute der Stunde (0 bis 59) |
| `semaphore` | Signal, auf das gewartet wird; genau eines von `at`, `every`, `hourly` oder `semaphore` |
| `catch_up` | `true` holt einen verpassten Termin nach |
| `text`, `warn` | Text der Durchsage; Warnzeit in Minuten beim Abmelden |
| `days` | Wochentage, 1 = Montag bis 7 = Sonntag |
| `timeout` | Höchstlaufzeit in Sekunden, Standard 300 |
| `enabled` | `false` schaltet den Eintrag ab |

Platzhalter im Befehl: `{python}` und `{dir}` (Ordner der Instanz).

## Verhalten
- Gestartet wird nur, solange die BBS läuft. Verpasste Zeiten werden nur mit `catch_up` nachgeholt.
- Bei `every` kommt der erste Lauf nach einem vollen Abstand.
- Läuft ein Ereignis noch, wird es nicht ein zweites Mal gestartet.
- Nach Ablauf von `timeout` wird das Programm beendet.
- Das Ende der Ausgabe steht in `bbs.log`, Start und Ergebnis im Audit-Log.
- Änderungen an der Datei gelten ohne Neustart. Ist sie fehlerhaft, läuft **kein** Ereignis; die Meldung steht im Protokoll.

## Sicherheit
Die Programme laufen mit allen Rechten der BBS. Trage nur ein, was du selbst geprüft hast. Die Umgebung ist auf `PATH`, `LANG`, `HOME` und `PHOSPHOR_DIR` beschränkt.
