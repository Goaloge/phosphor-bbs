# Plugins

Ein Plugin ist eine Python-Datei in `plugins/` der Instanz mit einer Funktion `setup(api)`. Aktiviert wird es in `config/bbs.json`:

```json
"plugins_enabled": ["hello", "quote"],
"plugins": {"quote": {"extra": ["Mein eigener Spruch"]}}
```

Mitgeliefert sind `hello` (Beispiel mit Zähler) und `quote` (Zitat des Tages). Ein eigenes Plugin:

```python
def setup(api):
    api.strings("de", {"my.title": "Mein Plugin"})
    @api.action("hi")                       # wird zu "<dateiname>.hi"
    async def hi(s, arg):
        await s.term.send("Hallo |UN!\n")
        await s.pause()
    api.menu_item("main", "X", "my.title", "meinplugin.hi")
    @api.on("login")
    def on_login(session):
        api.set("letzter", session.user["handle"])   # eigener Speicher (JSON)
```

Ereignisse: `startup`, `shutdown`, `login`, `logout`, `user_registered`, `message_posted`, `mail_sent`, `file_uploaded`, `oneliner_added`. Fehler in einem Plugin beenden weder den Anruf noch andere Plugins, sie landen im Log. Im Sysop-Menü zeigt `[X] Plugins`, was geladen ist und was nicht. **Plugins laufen mit allen Rechten des BBS-Prozesses – nur Code aus vertrauenswürdiger Quelle aktivieren.** Die vollständige Beschreibung steht im Kopf von [phosphor/plugins.py](phosphor/plugins.py).


## Verwalten in der Oberfläche (ab 0.71.0)
Unter **Erweiterungen → Plugins** schaltest du Plugins ein und aus, stellst sie ein, installierst sie aus einer ZIP-Datei und entfernst sie. Neu Installiertes ist aus. Änderungen wirken nach einem Neustart der BBS. Wer selbst welche schreiben will: [Plugins entwickeln](76-plugins-entwickeln.md).
