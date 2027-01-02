"""Anmelde-Meldung an die anderen Angemeldeten; Pfeil links/rechts blättert in Lightbar-Listen."""
import asyncio
from types import SimpleNamespace as N

from phosphor import listview, sysopchat
from phosphor.session import Session


def other(uid, level, notices=None):
    return N(user={"id": uid}, level=level, notices=[] if notices is None else notices,
             term=N(ansi=False), stream=N(), activity="menu", t=lambda k, **v: "%s %s" % (k, v["user"]))


async def announce():
    a, sysop, door = other(1, 10), other(2, 200), other(3, 10)
    me = N(user={"handle": "Neu", "invisible": 0}, level=10, node=4,
           server=N(nodes={1: a, 2: sysop, 3: door}, db=N(twits=lambda uid: {"neu"} if uid == 3 else set())))
    me.server.nodes[4] = me
    await Session._announce_login(me)
    assert a.notices == ["login.notice Neu"] and sysop.notices and not door.notices
    me.user["invisible"] = 1
    a.notices.clear(), sysop.notices.clear()
    await Session._announce_login(me)
    assert not a.notices and sysop.notices


async def paging():
    keys = []

    class Term:
        ansi, width, height = True, 80, 20

        def goto(self, x, y):
            return ""

        async def send(self, text, ctx=None):
            pass

        async def read_key(self):
            return keys.pop(0)

    s = N(term=Term(), ctx=lambda: {}, user={}, t=lambda k, **v: k, lang="de",
          server=N(config=N()), theme=N(screen=lambda *a: None))
    real = listview.barcolor.bar
    listview.barcolor.bar = lambda s: "|17|15"
    try:
        pick = lambda: listview.pick(s, 100, lambda i: ["Zeile %d" % i], header="Kopf\n")
        keys[:] = ["RIGHT", "ENTER"]
        ev, at = await pick()
        assert ev == "enter" and at > 5, (ev, at)
        page = at
        keys[:] = ["RIGHT", "RIGHT", "LEFT", "ENTER"]
        assert (await pick()) == ("enter", page)
        keys[:] = ["ESC"]
        assert (await pick())[0] == "back"
    finally:
        listview.barcolor.bar = real


asyncio.run(announce())
asyncio.run(paging())
print("PHASE 170 OK")
