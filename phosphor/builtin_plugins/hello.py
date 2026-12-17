"""Beispiel-Plugin: zeigt Menüpunkt, Texte (DE/EN), Speicher und Hooks.

Aktivieren in config/bbs.json:   "plugins_enabled": ["hello"]
Danach gibt es im Hauptmenü den Punkt [H].
"""


def setup(api):
    api.strings("en", {
        "hello.title": "Hello plugin",
        "hello.msg": "|10Hello, |15|UN|10! This menu was opened |15{n}|10 time(s); "
                     "the board has counted |15{logins}|10 login(s) since this plugin was enabled.",
    })
    api.strings("de", {
        "hello.title": "Hallo-Plugin",
        "hello.msg": "|10Hallo, |15|UN|10! Dieses Menü wurde |15{n}|10 Mal geöffnet; "
                     "seit Aktivierung des Plugins gab es |15{logins}|10 Anmeldungen.",
    })

    @api.on("login")
    def count_logins(session):                      # Hooks dürfen normale Funktionen oder async sein
        api.set("logins", api.get("logins", 0) + 1)

    @api.action("greet")
    async def greet(s, arg):
        n = api.get("visits", 0) + 1
        api.set("visits", n)
        await s.say("hello.msg", n=n, logins=api.get("logins", 0))
        await s.pause()

    api.menu_item("main", "I", "hello.title", "hello.greet")
