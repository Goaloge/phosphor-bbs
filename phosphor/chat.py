"""Mehrbenutzer-Chat: Räume, Privatnachrichten, Aktionen (/me), Sysop-Ruf.

Alles läuft im Speicher; es gibt keinen Verlauf. Jede Session im Chat hat eine Warteschlange, die der
Chat-Loop zusammen mit den Tastendrücken bedient, so wird eine halbfertige Eingabezeile nicht zerstört.
"""
from __future__ import annotations

import asyncio
import re
import time
from typing import Dict, List, Optional, Set

from .menus import LogoutRequest, action
from .telnet import Disconnected
from .terminal import esc

ROOM_RE = re.compile(r"^[a-z0-9_\-]{1,16}$")
MAX_ROOMS = 20
MAX_LEN = 200
FLOOD_COUNT, FLOOD_SECONDS = 6, 8.0
DEFAULT_ROOM = "main"
PAGE_COOLDOWN = 120.0


def in_hours(hours: str, now: str) -> bool:
    """Liegt `now` (HH:MM) im Zeitraum "HH:MM-HH:MM"? Darf über Mitternacht gehen; Unlesbares sperrt nicht."""
    m = re.match(r"^\s*(\d{1,2}):(\d\d)\s*-\s*(\d{1,2}):(\d\d)\s*$", hours)
    if not m:
        return True
    a, b = int(m.group(1)) * 60 + int(m.group(2)), int(m.group(3)) * 60 + int(m.group(4))
    t = int(now[:2]) * 60 + int(now[3:])
    return a <= t < b if a <= b else t >= a or t < b


class ChatHub:
    def __init__(self) -> None:
        self.rooms: Dict[str, Set] = {}           # Raumname -> Sessions
        self.queues: Dict[object, "asyncio.Queue[str]"] = {}
        self.room_of: Dict[object, str] = {}
        self.last_page: float = 0.0

    # --- Teilnehmer -------------------------------------------------------
    def join(self, sess, room: str) -> None:
        self.leave(sess, announce=True)
        self.rooms.setdefault(room, set()).add(sess)
        self.room_of[sess] = room
        self.queues.setdefault(sess, asyncio.Queue(maxsize=200))
        self.say(room, "|08* |15%s|08 %s|07" % (esc(sess.user["handle"]), sess.t("chat.joined")), skip=sess)

    def leave(self, sess, announce: bool = False) -> None:
        room = self.room_of.pop(sess, None)
        if room is None:
            return
        members = self.rooms.get(room, set())
        members.discard(sess)
        if not members:
            self.rooms.pop(room, None)
        elif announce:
            self.say(room, "|08* |15%s|08 %s|07" % (esc(sess.user["handle"]), sess.t("chat.left")))

    def drop(self, sess) -> None:
        self.leave(sess, announce=True)
        self.queues.pop(sess, None)

    # --- Nachrichten ---------------------------------------------------------
    def put(self, sess, text: str) -> None:
        q = self.queues.get(sess)
        if q is None:
            return
        if q.full():                              # langsamer Empfänger: älteste Zeile verwerfen
            try:
                q.get_nowait()
            except asyncio.QueueEmpty:
                pass
        q.put_nowait(text)

    def say(self, room: str, text: str, skip=None) -> None:
        for member in list(self.rooms.get(room, ())):
            if member is not skip:
                self.put(member, text)

    def members(self, room: str) -> List[str]:
        return sorted(m.user["handle"] for m in self.rooms.get(room, ()))

    def online(self) -> List[object]:
        return list(self.room_of)


def _hub(server) -> ChatHub:
    if not hasattr(server, "chat"):
        server.chat = ChatHub()
    return server.chat


async def _redraw(s, text: str, buf: List[str]) -> None:
    """Eine eingehende Zeile über der laufenden Eingabe ausgeben und die Eingabe neu zeichnen."""
    width = max(20, s.term.width - 1)
    await s.term.send("\r" + " " * width + "\r" + text + "|07\n|08>|07 |15" + esc("".join(buf)) + "|07")


def _find_online(server, handle: str):
    for sess in server.nodes.values():
        if sess.user and sess.user["handle"].lower() == handle.lower():
            return sess
    return None


async def _command(s, hub: ChatHub, line: str) -> Optional[str]:
    """Verarbeitet /Befehle. Gibt 'quit' zurück, wenn der Chat verlassen werden soll."""
    cmd, _, rest = line[1:].partition(" ")
    cmd, rest = cmd.lower(), rest.strip()
    me = s.user["handle"]
    room = hub.room_of[s]
    if cmd in ("q", "quit", "exit"):
        return "quit"
    if cmd in ("h", "help", "?"):
        await s.say("chat.help")
    elif cmd in ("w", "who"):
        for r in sorted(hub.rooms):
            await s.term.send("|11#%s|07 %s\n" % (esc(r), esc(", ".join(hub.members(r)))))
    elif cmd in ("r", "rooms"):
        for r in sorted(hub.rooms):
            await s.term.send("|11#%s|07 (%d)\n" % (esc(r), len(hub.rooms[r])))
    elif cmd in ("j", "join"):
        name = rest.lower().lstrip("#")
        if not ROOM_RE.match(name):
            await s.say("chat.room.bad")
        elif name not in hub.rooms and len(hub.rooms) >= MAX_ROOMS:
            await s.say("chat.room.full")
        elif name != room:
            hub.join(s, name)
            await s.say("chat.room.now", room=esc(name))
    elif cmd == "me":
        if rest:
            hub.say(room, "|13* %s %s|07" % (esc(me), esc(rest[:MAX_LEN])))
    elif cmd in ("m", "msg", "t", "tell"):
        target, _, text = rest.partition(" ")
        other = _find_online(s.server, target) if target else None
        text = text.strip()[:MAX_LEN]
        if other is None or other not in hub.queues or not text:
            await s.say("chat.msg.fail")
        else:
            hub.put(other, "|13[%s -> %s]|07 %s" % (esc(me), esc(other.user["handle"]), esc(text)))
            await s.term.send("|13[%s -> %s]|07 %s\n" % (esc(me), esc(other.user["handle"]), esc(text)))
    elif cmd == "page":
        sysops = [x for x in s.server.nodes.values() if x.user and x.level >= 200 and x is not s]
        now = time.time()
        hours = s.server.config.page_hours
        if hours and s.level < 200 and not in_hours(hours, time.strftime("%H:%M")):
            await s.say("chat.page.hours", hours=hours)
        elif now - hub.last_page < PAGE_COOLDOWN:
            await s.say("chat.page.wait")
        elif not sysops:
            await s.say("chat.page.none")
        else:
            hub.last_page = now
            for x in sysops:
                x.notices.append(x.t("chat.page.notice", user=me))
                if x in hub.queues:
                    hub.put(x, "|14*** %s ***|07" % esc(x.t("chat.page.notice", user=me)))
            await s.say("chat.page.sent")
    elif cmd == "kick" and s.level >= 200:
        other = _find_online(s.server, rest)
        if other is None or other not in hub.queues:
            await s.say("chat.msg.fail")
        else:
            hub.put(other, "|12*** %s ***|07" % esc(other.t("chat.kicked")))
            hub.leave(other, announce=True)
            hub.join(other, DEFAULT_ROOM)
            s.server.audit("%s chat-kicked %s" % (me, other.user["handle"]))
    else:
        await s.say("chat.unknown")
    return None


@action("chat")
async def chat(s, arg: str) -> None:
    hub = _hub(s.server)
    server = s.server
    s.activity = "chat"
    hub.join(s, DEFAULT_ROOM)
    await s.say("chat.title")
    await s.say("chat.help")
    await s.term.send("|08>|07 |15")
    buf: List[str] = []
    stamps: List[float] = []
    queue = hub.queues[s]
    key_task = asyncio.ensure_future(s.term.read_key())
    q_task = asyncio.ensure_future(queue.get())
    try:
        while True:
            done, _ = await asyncio.wait({key_task, q_task}, timeout=20.0,
                                         return_when=asyncio.FIRST_COMPLETED)
            await s.enforce_limits()                  # Tageslimit und Durchsagen auch im Chat
            if q_task in done:
                await _redraw(s, q_task.result(), buf)
                q_task = asyncio.ensure_future(queue.get())
            if key_task not in done:
                continue
            key = key_task.result()                   # IdleTimeout/Disconnected steigen hier auf
            key_task = asyncio.ensure_future(s.term.read_key())
            if key == "ENTER":
                line = "".join(buf).strip()
                buf.clear()
                if line and not line.startswith("/"):       # eigene Eingabezeile durch die formatierte Zeile ersetzen
                    await s.term.send("\r" + " " * max(20, s.term.width - 1) + "\r|07")
                else:
                    await s.term.send("|07\n")
                if line.startswith("/"):
                    if await _command(s, hub, line) == "quit":
                        break
                elif line:
                    now = time.time()
                    stamps[:] = [t for t in stamps if now - t < FLOOD_SECONDS] + [now]
                    if len(stamps) > FLOOD_COUNT:
                        await s.say("chat.flood")
                    else:
                        room = hub.room_of[s]
                        hub.say(room, "|11%s|08:|07 %s" % (esc(s.user["handle"]), esc(line[:MAX_LEN])), skip=s)
                        await s.term.send("|10%s|08:|07 %s\n" % (esc(s.user["handle"]), esc(line[:MAX_LEN])))
                await s.term.send("|08>|07 |15")
            elif key == "BACKSPACE":
                if buf:
                    buf.pop()
                    await s.term.send("\b \b")
            elif key == "ESC":
                pass
            elif len(key) == 1 and key.isprintable() and len(buf) < MAX_LEN:
                buf.append(key)
                await s.term.send(esc(key))
    finally:
        for t in (key_task, q_task):
            t.cancel()
        hub.drop(s)
        s.activity = "menu"
    await s.term.send("|07\n")
