# Plugins entwickeln (API 1)

So schreibt jeder eine Erweiterung, ohne den Code der BBS zu kennen. Zugesichert ist, was auf dieser Seite steht.

## Schnellstart
```bash
python3 -m phosphor plugin new weather
```
```bash
python3 -m phosphor plugin test weather
```
`test` startet eine Wegwerf-BBS auf deinem Rechner und zeigt Adresse und Testzugang. Nach Änderungen neu starten. Fertig? `plugin check weather` meldet Probleme, `plugin pack weather` baut die ZIP-Datei zum Weitergeben.

## Aufbau
```
weather/
  plugin.json      Angaben
  main.py          setup(api)
  lang/de.json     Texte, jeder Schlüssel beginnt mit "weather."
  lang/en.json
  screens/         ANSI-Bilder
  README.md
```

```json
{
  "name": "weather",
  "title": {"de": "Wetter", "en": "Weather"},
  "version": "1.0.0",
  "api": 1,
  "author": "Your handle",
  "license": "MIT",
  "description": {"de": "Zeigt das Wetter.", "en": "Shows the weather."},
  "uses": ["internet"],
  "requires": [],
  "settings": [
    {"key": "url", "type": "text", "default": "https://example.org/weather.txt", "label": {"de": "Adresse", "en": "Address"}}
  ]
}
```

- `settings`: Typen `text`, `number`, `bool`, `choice` (mit `choices`), `secret`. Die Oberfläche baut daraus ein Formular.
- `uses` ist eine Selbstauskunft für den Sysop und wird nicht erzwungen. `requires` installiert nichts.

Bilder aus `screens/` zeigst du mit `call.screen("name")`. Der Sysop kann sie im ANSI-Editor ändern (ab 0.96.0): Dort heißen sie `<plugin>-<name>.ans`, die geänderte Fassung liegt im Theme, hat Vorrang und übersteht Plugin-Updates. Löschen stellt das Original wieder her.

## Beispiel
```python
import urllib.request


def setup(api):
    @api.action("show")
    async def show(call, arg):
        def load():
            with urllib.request.urlopen(api.settings["url"], timeout=10) as r:
                return r.read(2000).decode("utf-8", "replace")

        try:
            text = await api.run_blocking(load)
        except OSError:
            await call.say("weather.error")
        else:
            await call.write("\n" + call.clean(text) + "\n")
        await call.pause()

    api.menu_item("main", "Z", "weather.title", "weather.show")
```

## api (in setup)
| Funktion | Zweck |
|---|---|
| `@api.action("name")` | Menüaktion `<plugin>.name`, bekommt `(call, arg)` |
| `api.menu_item(menü, taste, textschlüssel, aktion, level=0)` | Menüpunkt; ist die Taste belegt, sieht der Sysop einen Hinweis |
| `@api.on("ereignis")` | auf etwas reagieren |
| `@api.every(minutes=30)` | wiederkehrende Aufgabe |
| `api.get / set / delete(schlüssel)` | eigener Speicher (JSON) |
| `api.settings`, `api.log`, `api.data_dir` | Einstellungen, Protokoll, Ordner für eigene Dateien (gesichert) |
| `await api.run_blocking(funktion, …)` | Langsames auslagern |

## call (ein Anruf)
`await call.say(key, **werte)`, `call.write(text)`, `call.screen(name)`, `call.ask(key, maxlen=40, secret=False)`, `call.key()`, `call.confirm(key)`, `call.choose(zeilen, title="")` (Lightbar, liefert Nummer oder `None`), `call.pause()`. Ohne `await`: `call.clean(text)`, `call.add_time(minuten)`, `call.user` (`id`, `handle`, `level`, `lang`, `location`), `call.node`, `call.width`, `call.height`, `call.ansi`.

## api.bbs
| Funktion | Zweck |
|---|---|
| `users.get(id)`, `users.find(handle)`, `users.online()` | ohne Passwort, E-Mail, Geburtsdatum |
| `areas.list(user)`, `areas.post(bereich, user, betreff, text)` | mit den Rechten dieses Benutzers; Netzbretter nur, wenn der Sysop es erlaubt |
| `mail.send(von, an, betreff, text)`, `oneliners.add(user, text)` | private Nachricht, Einzeiler |
| `files.areas(user)`, `files.list(bereich, user)` | Dateilisten, nur lesen |

## Ereignisse
| Ereignis | Argumente |
|---|---|
| `startup`, `shutdown` | keine |
| `login`, `logout` | `call` |
| `user_registered` | `call`, `user` |
| `message_posted` | `call` (oder `None`), `area`, `message_id`, `subject` |
| `mail_sent` | `call`, `to_user`, `subject` |
| `file_uploaded` | `call`, `file_id`, `name`, `status` |
| `download` | `call`, `file_id`, `name` |
| `oneliner_added` | `call`, `text` |
| `message_received` | `area`, `message_id`, `subject` |
| `netmail_received` | `to_user`, `subject` |
| `file_received` | `area`, `name`, `file_id` |

## Gute Gewohnheiten
- Nichts blockieren; Ereignisse und wiederkehrende Aufgaben werden nach 30 Sekunden abgebrochen.
- Texte immer in beiden Sprachen.
- Eingaben von Anrufern nie ungeprüft in Dateinamen, Befehle oder SQL geben, fremden Text mit `call.clean` ausgeben.

## Verträglichkeit
`"api": 1` bleibt gültig, solange nur ergänzt wird. `api.server` und `api.db` gibt es weiterhin, sie sind aber **intern ohne Zusage**. Alte Plugins aus einer einzelnen Datei bekommen wie bisher die Sitzung statt `call`.

**Ein Plugin kann alles, was die BBS kann.** Die Schnittstelle ist keine Abschottung. Wer Trennung braucht, nimmt eine [Door](70-doors.md).

## Fremde Erweiterungen
Die Liste steht in `PLUGINS.md` im [GitHub-Repository](https://github.com/Goaloge/phosphor-bbs). Eintragen per Pull Request.
