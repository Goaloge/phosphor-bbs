"""Beispiel: Zitat des Tages (wechselt täglich)."""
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
    @api.action("show")
    async def show(call, arg):
        own = api.settings.get("extra") or []
        if isinstance(own, str):
            own = [t.strip() for t in own.split(";") if t.strip()]
        quotes = QUOTES + [str(q) for q in own]
        text = quotes[int(time.time() // 86400) % len(quotes)]
        await call.say("quote.head")
        await call.write("\n  |15" + call.clean(text) + "|07\n\n")
        await call.pause()

    api.menu_item("main", "D", "quote.title", "quote.show")
