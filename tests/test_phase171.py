"""Anruf-Bildschirm beim Abmelden (`dialout`): anrufen, auflegen, doch bleiben."""
import asyncio
from types import SimpleNamespace as N

from phosphor import extras, menus

ROW = {"name": "Beispiel", "host": "bbs.example.org", "port": 23}


def session(rows, answers, dial=True, level=10):
    said, calls = [], []

    async def send(*a):
        pass

    async def say(key, **kw):
        said.append(key)

    async def prompt(*a, **kw):
        return answers.pop(0)

    s = N(user={"id": 1, "handle": "x"}, level=level, say=say, prompt=prompt, said=said, calls=calls, activity="menu",
          term=N(ansi=False, send=send), s=None,
          server=N(config=N(bbslist_dial=dial, bbslist_dial_level=10), db=N(list_bbs=lambda *a: rows)))
    return s


async def main():
    dialled = []

    async def fake_dial(s, b):
        dialled.append(b["host"])

    real_dial, extras._dial = extras._dial, fake_dial
    try:
        for kw in ({"dial": False}, {"level": 5}):                        # nicht erlaubt: nichts erscheint
            s = session([ROW], [], **kw)
            await extras.dialout(s, "")
            assert not s.said
        s = session([], [])                                               # leere Liste: nichts erscheint
        await extras.dialout(s, "")
        assert not s.said
        s = session([ROW], ["1", ""])                                     # anrufen, danach auflegen
        await extras.dialout(s, "")
        assert dialled == ["bbs.example.org"] and not getattr(s, "stay", False)
        s = session([ROW], ["z"])
        await extras.dialout(s, "")
        assert s.stay
    finally:
        extras._dial = real_dial

    async def flow(s, menu_id):
        s.stay = s.choose_stay

    real_flow, menus.run_flow = menus.run_flow, flow
    try:
        s = N(choose_stay=True)
        await menus.ACTIONS["logout"](s, "")                              # geblieben: keine Abmeldung
        assert not s.logging_off and not s.stay
        s.choose_stay = False
        try:
            await menus.ACTIONS["logout"](s, "")
            raise AssertionError("keine Abmeldung")
        except menus.LogoutRequest:
            pass
    finally:
        menus.run_flow = real_flow


asyncio.run(main())
print("PHASE 171 OK")
