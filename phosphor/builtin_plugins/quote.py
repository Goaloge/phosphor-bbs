"""Beispiel-Plugin: Zitat des Tages (wechselt täglich).

Aktivieren:   "plugins_enabled": ["quote"]
Eigene Sprüche ergänzen:   "plugins": {"quote": {"extra": ["Mein Spruch", "Noch einer"]}}
"""
import time

QUOTES = [
    "A BBS is a place where every question gets an answer - eventually, and usually three.",
    "Always back up before you try the clever thing.",
    "The best modem noise is the one that ends in a connect.",
    "Read the file_id.diz. Then read it again.",
    "Low bandwidth builds strong sentences.",
    "A good handle is a promise; a bad one is a pun.",
    "One more line, then I will log off.",
    "Every sysop knows: uptime is a story, downtime is a lesson.",
    "Fifty-six kilobits are plenty if the conversation is good.",
    "Hotkeys are faster than any mouse.",
    "Zmodem never forgets where you stopped.",
    "Be kind to the new user; you were one once.",
]


def setup(api):
    api.strings("en", {"quote.title": "Quote of the day", "quote.head": "|11=== Quote of the day ==="})
    api.strings("de", {"quote.title": "Zitat des Tages", "quote.head": "|11=== Zitat des Tages ==="})

    @api.action("show")
    async def show(s, arg):
        quotes = QUOTES + [str(q) for q in api.settings.get("extra", [])]
        text = quotes[int(time.time() // 86400) % len(quotes)]
        await s.say("quote.head")
        await s.term.send("\n  |15%s|07\n\n" % text.replace("|", "/"))
        await s.pause()

    api.menu_item("main", "D", "quote.title", "quote.show")
