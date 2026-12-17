# Kurze Anleitungen

## Eine eigene Infoseite ins Hauptmenü hängen
1. Lege `instance/themes/default/screens/faq.de.ans` an (normaler Text mit Farbcodes), bei Bedarf auch `faq.en.ans`:

```
|CL|14Häufige Fragen|07

Hallo |UN, willkommen bei |BN.
```

2. Oberfläche → Menüs → `main` → neuer Punkt: Taste `I`, Text „Infos“, Aktion `show:faq`.
3. Speichern. Die laufende BBS übernimmt das ohne Neustart.

## Ein privates Brett für eine Gruppe
1. Sysop-Menü `S` → `G`: Gruppe `stammtisch` anlegen, mit `A` Mitglieder hinzufügen.
2. `S` → `M`: Bereich anlegen, dann `G` und `stammtisch` eintragen.
3. Prüfen mit einem Testkonto, das nicht Mitglied ist: Der Bereich darf nicht auftauchen.

## Ein Menüpunkt nur am Wochenende
Setze beim Menüpunkt den Zugriffs-Ausdruck `w6-7`. Weitere Beispiele: `s50` (ab Stufe 50), `p3 a30` (drei freigegebene Uploads und 30 Tage dabei). Das Werkzeug `S` → `A` zeigt, wer einen Ausdruck erfüllt.

## Neue Benutzer erst nach E-Mail-Bestätigung
1. Einstellungen → E-Mail: `relay_host`, `relay_port`, `relay_user`, `relay_password`, `relay_from`.
2. Einstellungen → Benutzer: `email_verify` an, `new_user_level` 20, `verify_level` 5.
3. Bereiche, die nur Bestätigte nutzen sollen, auf Lese- oder Schreibstufe 20 setzen.
4. Mit einem Testkonto durchspielen.

## Uploads mit Ratio
Setze `ratio_enabled` an, `ratio_factor` 3 und `ratio_start_mb` 10. Wer 1 MB hochlädt und freigeschaltet wird, darf 3 MB laden. Einen Bereich für Neulinge mit „Gratis-Downloads“ markieren.

## Ein eigenes kleines Door
1. `instance/doors/hallo.py`:

```python
name = input("Wie heisst du? ")
print("Hallo", name)
input("Enter ... ")
```

2. In `config/doors.json` ergänzen (den Pfad zu deiner Instanz einsetzen):

```json
{"key": "H", "name": "Hallo", "command": ["{python}", "/pfad/zu/instance/doors/hallo.py"]}
```

3. Hauptmenü `G` → `H`.

## Die BBS sicher ins Internet stellen
1. `python3 -m phosphor cert --host deine.domain`, dann `tls_port` 2325 setzen.
2. Optional SSH (`ssh_port` 2222).
3. Im Router nur die verschlüsselten Ports freigeben.
4. `allow_new_users`, Passwort-Richtlinie und `ban_after_fails` prüfen.
5. Sicherung auf ein zweites Gerät kopieren.

## Umzug auf einen anderen Rechner
1. `python3 -m phosphor backup`, Archiv aus `data/backups/` kopieren. Dateibereiche nur dabei, wenn `backup_files` an ist.
2. Am neuen Rechner Phosphor installieren und `python3 -m phosphor restore <Archiv>` bei gestoppter BBS.
3. Dateiordner außerhalb der Instanz selbst mitkopieren.
