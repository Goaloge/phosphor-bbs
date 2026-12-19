"""Beispiel: Menüpunkt, Texte, Speicher und Ereignis."""


def setup(api):
    @api.on("login")
    def count_logins(call):                          # Ereignisse dürfen normale Funktionen oder async sein
        api.set("logins", api.get("logins", 0) + 1)

    @api.action("greet")
    async def greet(call, arg):
        visits = api.get("visits", 0) + 1
        api.set("visits", visits)
        await call.say("hello.msg", n=visits, logins=api.get("logins", 0))
        await call.pause()

    api.menu_item("main", "I", "hello.title", "hello.greet")
