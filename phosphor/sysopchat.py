"""Sysop-Chat: ein Anrufer ruft den Sysop, beide sprechen auf geteiltem Bildschirm (oben der Sysop, unten der Anrufer).

Jede Taste geht sofort zur Gegenseite, wie in den klassischen Mailboxen. Beide Seiten bekommen dieselbe Folge von Ereignissen
und zeichnen daraus ihr Bild; so sehen beide dasselbe. Ohne ANSI gibt es eine einfache Zeilenansicht.

Der Sysop wird gerufen, indem seine Sitzung sofort eine Banner-Zeile ganz oben und einen Glockenton bekommt (nur wenn gerade nichts
Empfindliches läuft: kein Spiel, keine Dateiübertragung), alle 20 Sekunden erneut. Außerdem steht der Ruf als Durchsage bereit.
"""
from __future__ import annotations

import asyncio
import re
import secrets
import time
from typing import Dict, List, NamedTuple, Optional, Tuple

from . import push
from . import listview
from .chat import in_hours
from .menus import action
from .terminal import esc

ALERT_EVERY = 20.0                  # Sekunden zwischen zwei Rufen an den Sysop
ALERT_TIMES = 6
PAGE_PAUSE = 60.0                   # nach einem unbeantworteten Ruf frühestens nach so vielen Sekunden wieder rufen
MAX_LINE = 300
MIN_SIZE = (40, 14)                 # kleinere Fenster: einfache Zeilenansicht

Event = Tuple


class WebSysop:
    """Der Sysop, der den Ruf im Backend (Browser) angenommen hat: kein Terminal, nur Name und Stufe."""
    web = True
    level = 255

    def __init__(self, handle: str) -> None:
        self.user = {"handle": handle}


class Call:
    """Ein Ruf: der Anrufer, der (später) antwortende Sysop und je eine Warteschlange mit den Ereignissen.
    Außerdem führt der Ruf Protokoll (fertige Zeilen und die gerade getippten), damit das Backend ihn anzeigen kann."""

    def __init__(self, caller) -> None:
        self.id = secrets.token_hex(4)
        self.caller = caller
        self.sysop = None
        self.started = time.time()
        self.ended = False
        self.ended_at = 0.0
        self.queues: Dict[str, "asyncio.Queue[Event]"] = {"user": asyncio.Queue(), "sysop": asyncio.Queue()}
        self.alerts: Optional["asyncio.Future"] = None
        self.log: List[List[str]] = []
        self.partial = {"user": "", "sysop": ""}

    def emit(self, event: Event) -> None:
        kind = event[0]
        if kind in ("c", "b", "n"):
            role = event[1]
            if kind == "c":
                self.partial[role] += event[2]
            elif kind == "b":
                self.partial[role] = self.partial[role][:-1]
            else:
                text, self.partial[role] = self.partial[role], ""
                if text.strip():
                    self.log.append([role, text])
                    del self.log[:-200]
        for q in self.queues.values():
            q.put_nowait(event)


def _calls(server) -> Dict[object, Call]:
    if not hasattr(server, "sysopcalls"):
        server.sysopcalls = {}
        server.sysopcalls_last = {}
    return server.sysopcalls


WEB_NAME_MAX = 40
RECENT_SECONDS = 30.0                 # beendete Rufe bleiben so lange im Backend sichtbar


def _recent(server) -> Dict[str, Call]:
    if not hasattr(server, "sysopcalls_recent"):
        server.sysopcalls_recent = {}
    return server.sysopcalls_recent


def snapshot(server) -> List[dict]:
    """Die Rufe für das Backend (steht in online.json): wer ruft, wer antwortet, Verlauf und die gerade getippten Zeilen."""
    now = time.time()
    recent = _recent(server)
    for cid in [i for i, c in recent.items() if c.ended and now - c.ended_at > RECENT_SECONDS]:
        del recent[cid]
    out = []
    for c in sorted(recent.values(), key=lambda c: c.started):
        sysop = c.sysop.user["handle"] if c.sysop is not None else None
        out.append({"id": c.id, "caller": c.caller.user["handle"], "node": c.caller.node, "since": int(c.started),
                    "sysop": sysop, "web": bool(getattr(c.sysop, "web", False)), "ended": c.ended,
                    "log": c.log[-60:], "partial": dict(c.partial)})
    return out


def web_request(server, op: str, cid: str, text: str = "") -> None:
    """Eine Anfrage aus dem Backend: annehmen, sprechen oder beenden."""
    call = _recent(server).get(cid)
    if call is None or call.ended:
        return
    if op == "answer" and call.sysop is None:
        call.sysop = WebSysop((server.config.sysop_name or "Sysop")[:WEB_NAME_MAX])
        server.audit("sysop chat answered in the control panel: %s" % call.caller.user["handle"])
        call.emit(("sys", "joined"))
    elif op == "say" and isinstance(call.sysop, WebSysop):
        for ch in text[:MAX_LINE]:
            if ch.isprintable():
                call.emit(("c", "sysop", ch))
        call.emit(("n", "sysop"))
    elif op == "end" and isinstance(call.sysop, WebSysop):
        call.emit(("end", "sysop"))


def pending(server) -> List[Call]:
    return sorted((c for c in _calls(server).values() if c.sysop is None and not c.ended), key=lambda c: c.started)


def sysops_online(server, caller=None) -> list:
    return [x for x in server.nodes.values() if x.user and x.level >= 200 and x is not caller]


# --- Den Sysop rufen ---------------------------------------------------------------------------------------------

def _safe_to_interrupt(x) -> bool:
    """Darf eine Zeile sofort auf den Bildschirm dieser Sitzung geschrieben werden?"""
    if not x.term.ansi or getattr(x.stream, "transfer", False):
        return False
    return not str(x.activity).startswith(("door:", "telnet", "qwk", "login"))


def banner_text(x, who: str) -> str:
    """Die Banner-Zeile für den Sysop: ganz oben, volle Breite, Cursor und Bildschirm bleiben sonst unberührt."""
    width = max(20, x.term.width)
    line = listview.pad(" " + x.t("sysopchat.banner", user=esc(who)), width)
    return "\x1b7" + x.term.goto(1, 1) + x.t("sysopchat.banner.color") + line + "|16|07\x1b8"


async def show_line(x, text: str) -> bool:
    """Eine Meldung sofort ganz oben in eine Sitzung schreiben, ohne Klingel. False, wenn das gerade nicht geht."""
    if not _safe_to_interrupt(x):
        return False
    line = listview.pad(" " + text, max(20, x.term.width))
    try:
        await x.term.send("\x1b7" + x.term.goto(1, 1) + x.t("sysopchat.banner.color") + line + "|16|07\x1b8", x.ctx())
    except Exception:                                           # Verbindung weg o. Ä.: die Sitzung räumt selbst auf
        return False
    return True


async def _ring(x, who: str) -> bool:
    """Bell und Banner sofort an den Sysop. False, wenn das gerade nicht geht (dann bleibt die Durchsage)."""
    if not _safe_to_interrupt(x):
        return False
    bell = "\x07" if x.server.config.page_bell else ""
    try:
        await x.term.send(bell + banner_text(x, who), x.ctx())
    except Exception:                                           # Verbindung weg o. Ä.: die Sitzung räumt selbst auf
        return False
    return True


async def _alert_loop(call: Call) -> None:
    server, who = call.caller.server, call.caller.user["handle"]
    for n in range(ALERT_TIMES):
        for x in sysops_online(server, call.caller):
            shown = await _ring(x, who)
            if n == 0 and not shown and len(x.notices) < 20:
                x.notices.append(x.t("sysopchat.notice", user=esc(who)))
        await asyncio.sleep(ALERT_EVERY)
        if call.sysop is not None or call.ended:
            return


# --- Bilder aus dem Theme ----------------------------------------------------------------------------------------
# Beide Fenster sind Anzeigedateien des Themes (`sysopchat_ring`, `sysopchat_split`) und lassen sich im ANSI-Editor ändern.
# Zeichen mit Sonderbedeutung (`|S1` usw.) nehmen keinen Platz ein; sie markieren nur die Stelle, an der die BBS etwas einsetzt.
FIELDS = {"S1": 0, "S2": 0, "U1": 0, "U2": 0,                      # Ecken der beiden Textbereiche (erste und letzte Zelle)
          "ST": 40, "SN": 20, "CN": 20, "WT": 5, "WL": 5, "BA": 30}  # Felder mit fester Breite
_TOKEN = re.compile(r"\|(?:[0-9]{2}|[A-Z][A-Z0-9])|\x1b\[[0-9;?]*[A-Za-z]|\r|\n|.", re.S)


class Art(NamedTuple):
    text: str                          # das Bild ohne die Marken
    marks: Dict[str, Tuple[int, int, str]]   # Name -> (Spalte, Zeile, Farbe an dieser Stelle)
    rows: int
    cols: int


def parse_art(text: str) -> Art:
    out: List[str] = []
    marks: Dict[str, Tuple[int, int, str]] = {}
    x = y = 1
    cols = 0
    state: List[str] = []
    for tok in _TOKEN.findall(text):
        if tok == "\n" or tok == "|CR":
            out.append(tok)
            x, y = 1, y + 1
        elif tok.startswith("|") and len(tok) == 3 and tok != "|PI":
            if tok[1:] in FIELDS:
                marks[tok[1:]] = (x, y, "".join(state))
                continue
            out.append(tok)
            if tok in ("|07", "|RS"):
                state = [tok]
            elif tok[1:].isdigit():
                state = (state + [tok])[-6:]
        elif tok.startswith("\x1b["):
            out.append(tok)
            if tok.endswith("m"):
                state = [] if tok[2:-1] in ("", "0") else (state + [tok])[-6:]
        elif tok == "\r":
            out.append(tok)
        else:
            out.append(tok)
            x += 1
            cols = max(cols, x - 1)
    return Art("".join(out), marks, y if x > 1 else y - 1, cols)


# --- Bildschirm --------------------------------------------------------------------------------------------------

class Pane:
    """Der Text einer Seite: fertige Zeilen und die Zeile, die gerade getippt wird."""

    def __init__(self, height: int, width: int) -> None:
        self.height, self.width = height, width
        self.lines: List[str] = []
        self.cur = ""

    def add(self, ch: str) -> bool:
        """Zeichen anhängen. True, wenn dabei umbrochen wurde (dann muss der ganze Bereich neu gezeichnet werden)."""
        self.cur += ch
        if len(self.cur) <= self.width:
            return False
        cut = self.cur.rfind(" ", 0, self.width + 1)
        if cut <= 0:
            cut = self.width
        self.lines.append(self.cur[:cut].rstrip())
        self.cur = self.cur[cut:].lstrip()
        return True

    def back(self) -> None:
        self.cur = self.cur[:-1]

    def enter(self) -> None:
        self.lines.append(self.cur)
        self.cur = ""
        del self.lines[:-200]

    def shown(self) -> List[str]:
        return (self.lines + [self.cur])[-self.height:]

    def cur_row(self) -> int:
        return min(len(self.lines), self.height - 1)


class View:
    def __init__(self, s, call: Call, role: str) -> None:
        self.s, self.call, self.role = s, call, role
        term = s.term
        self.ansi = bool(term.ansi and term.width >= MIN_SIZE[0] and term.height >= MIN_SIZE[1])
        self.w = max(20, term.width)
        self.inner = self.w - 4
        self.status = ""
        self.mode = "split"                                         # "ring": Ruf-Fenster, solange noch niemand angenommen hat
        self.partial = {"sysop": "", "user": ""}                    # nur einfache Ansicht
        art: List[str] = listview.art_lines(s, "head_sysopchat", self.w) if self.ansi else []
        if term.height - len(art) < 14:
            art = []
        self.art = art
        self.y0 = len(art) + 1                                      # obere Kante
        free = term.height - len(art) - 5 if self.ansi else 0
        self.panes = {"sysop": Pane(max(1, free // 2), self.inner), "user": Pane(max(1, free - free // 2), self.inner)}
        self.frame = s.t("list.frame")
        self.accent = s.t("list.title")
        self.color = {"sysop": s.t("sysopchat.color.sysop"), "user": s.t("sysopchat.color.user")}
        self.fl = self.rl = None                                    # Bilder aus dem Theme; ohne sie (oder bei zu kleinem Fenster) zeichnet die BBS selbst
        self.rect: Dict[str, Tuple[int, int, int, int]] = {}
        if self.ansi:
            self.fl = self._art("sysopchat_split", ("S1", "S2", "U1", "U2"))
            self.rl = self._art("sysopchat_ring", ())
        if self.fl is not None:
            m = self.fl.marks
            for role, (a, b) in (("sysop", ("S1", "S2")), ("user", ("U1", "U2"))):
                (x1, y1, _), (x2, y2, _) = m[a], m[b]
                if x2 < x1 or y2 < y1:
                    self.fl = None
                    break
                self.rect[role] = (x1, y1, x2 - x1 + 1, y2 - y1 + 1)
        if self.fl is not None:
            self.panes = {r: Pane(h, w) for r, (_, _, w, h) in self.rect.items()}

    def _art(self, name: str, need: Tuple[str, ...]) -> Optional[Art]:
        s = self.s
        text = s.theme.screen(name, s.lang, s.term.columns)
        if not text:
            return None
        art = parse_art(text)
        if art.rows > s.term.height or art.cols > s.term.columns or not all(k in art.marks for k in need):
            return None
        return art

    def _field(self, art: Art, name: str, text: str) -> str:
        m = art.marks.get(name)
        if m is None:
            return ""
        width = max(1, min(FIELDS[name], art.cols - m[0] + 1))
        return self.s.term.goto(m[0], m[1]) + m[2] + listview.pad(text, width) + "|07"

    # -- Namen und Beschriftung
    def name(self, role: str) -> str:
        if role == "user":
            return self.call.caller.user["handle"]
        return self.call.sysop.user["handle"] if self.call.sysop is not None else self.s.server.config.sysop_name

    def _label(self, role: str) -> str:
        who = esc(self.name(role))
        text = self.s.t("sysopchat.label.sysop" if role == "sysop" else "sysopchat.label.user", name=who)
        return text + (self.s.t("sysopchat.you") if role == self.role else "")

    def _title(self) -> str:
        key = "sysopchat.title.live" if self.call.sysop is not None else "sysopchat.title.wait"
        return " %s " % self.s.t(key, user=esc(self.name("user")), sysop=esc(self.name("sysop")))

    # -- Zeilen des Rahmens
    def _top(self) -> str:
        c, w = self.frame, self.w
        title = listview.clip(self._title(), w - 8)
        return c + "╔═╡" + self.accent + title + c + "╞" + "═" * max(0, w - 5 - listview.visible_len(title)) + "╗|07"

    def _divider(self, role: str) -> str:
        c, w = self.frame, self.w
        label = " %s " % listview.clip(self._label(role), w - 8)
        return c + "╟─╡" + self.color[role] + label + c + "╞" + "─" * max(0, w - 5 - listview.visible_len(label)) + "╢|07"

    def _bottom(self) -> str:
        return self.frame + "╚" + "═" * (self.w - 2) + "╝|07"

    def _row(self, role: str, i: int) -> str:
        pane = self.panes[role]
        rows = pane.shown()
        text = rows[i] if i < len(rows) else ""
        return "%s║|07 %s%s|07 %s║|07" % (self.frame, self.color[role], listview.pad(esc(text), self.inner), self.frame)

    def _hint(self) -> str:
        hint = self.s.t("sysopchat.hint")
        line = ("|14%s |08· %s" % (self.status, hint)) if self.status else "|08" + hint
        return listview.clip(line, self.w) + "|07\x1b[K"

    # -- Zeichnen
    def _where(self, role: str) -> int:
        """Erste Bildschirmzeile des Bereichs."""
        return self.y0 + 2 if role == "sysop" else self.y0 + 3 + self.panes["sysop"].height

    def _cursor(self) -> str:
        pane = self.panes[self.role]
        if self.fl is not None:
            x, y, w, _ = self.rect[self.role]
            return self.s.term.goto(x + min(len(pane.cur), w - 1), y + pane.cur_row())
        return self.s.term.goto(3 + min(len(pane.cur), self.inner - 1) , self._where(self.role) + pane.cur_row())

    def _pane_out(self, role: str, only_current: bool = False) -> str:
        goto, top, pane = self.s.term.goto, self._where(role), self.panes[role]
        rows = [pane.cur_row()] if only_current else range(pane.height)
        if self.fl is not None:
            x, y, w, _ = self.rect[role]
            shown = pane.shown()
            return "".join(goto(x, y + i) + self.color[role] + listview.pad(esc(shown[i] if i < len(shown) else ""), w) + "|07" for i in rows)
        return "".join(goto(1, top + i) + self._row(role, i) for i in rows)

    def _fields(self) -> str:
        art = self.fl
        return (self._field(art, "SN", esc(self.name("sysop"))) + self._field(art, "CN", esc(self.name("user")))
                + self._field(art, "ST", "|14" + esc(self.status)))

    def _all(self) -> str:
        goto = self.s.term.goto
        if self.fl is not None:
            return "|CL" + self.fl.text + self._fields() + self._pane_out("sysop") + self._pane_out("user") + self._cursor()
        out = ["|CL"] + [line + "|16|07\n" for line in self.art]
        out.append(goto(1, self.y0) + self._top())
        out.append(goto(1, self.y0 + 1) + self._divider("sysop") + self._pane_out("sysop"))
        out.append(goto(1, self.y0 + 2 + self.panes["sysop"].height) + self._divider("user") + self._pane_out("user"))
        out.append(goto(1, self.y0 + 3 + self.panes["sysop"].height + self.panes["user"].height) + self._bottom())
        out.append(goto(1, self.s.term.height) + self._hint())
        return "".join(out) + self._cursor()

    # -- Ruf-Fenster (der Anrufer wartet, noch kein geteilter Bildschirm)
    def _ring(self) -> str:
        s, w, goto = self.s, self.w, self.s.term.goto
        now = time.time()
        elapsed = int(now - self.call.started)
        left = max(0, int(s.server.config.page_wait_minutes * 60 - elapsed))
        track = 30
        pos = int(now * 6) % (2 * track - 2)
        pos = pos if pos < track else 2 * track - 2 - pos
        bar = "|08" + "░" * pos + "|12█|08" + "░" * (track - 1 - pos)
        if self.rl is not None:                                     # das Bild des Themes: nur die Felder neu schreiben
            art = self.rl
            return (self._field(art, "CN", esc(self.name("user"))) + self._field(art, "BA", bar)
                    + self._field(art, "WT", "%d:%02d" % divmod(elapsed, 60)) + self._field(art, "WL", "%d:%02d" % divmod(left, 60))
                    + goto(1, min(s.term.height, art.rows)))
        c, inner = self.frame, w - 4
        row = lambda text: "%s║|07 %s|07 %s║|07" % (c, listview.pad(text, inner), c)
        title = " %s " % listview.clip(s.t("sysopchat.ring.title"), w - 8)
        lines = [c + "╔═╡" + self.accent + title + c + "╞" + "═" * max(0, w - 5 - listview.visible_len(title)) + "╗|07",
                 row(""), row(s.t("sysopchat.ring.who", user=esc(self.name("user")))), row(""), row("  " + bar + "|07"), row(""),
                 row(s.t("sysopchat.ring.time", t="%d:%02d" % divmod(elapsed, 60), left="%d:%02d" % divmod(left, 60))), row(""),
                 c + "╚" + "═" * (w - 2) + "╝|07"]
        out = "".join(goto(1, self.y0 + n) + line for n, line in enumerate(lines))
        return out + goto(1, s.term.height) + "|08" + listview.clip(s.t("sysopchat.ring.hint"), w) + "|07\x1b[K" + goto(1, s.term.height)

    async def ring_tick(self) -> None:
        await self.s.term.send(self._ring(), self.s.ctx())

    async def start(self) -> None:
        if self.ansi and self.mode == "ring" and self.rl is not None:
            await self.s.term.send("|CL" + self.rl.text + self._ring(), self.s.ctx())
        elif self.ansi and self.mode == "ring":
            await self.s.term.send("|CL" + "".join(line + "|16|07\n" for line in self.art) + self._ring(), self.s.ctx())
        elif self.ansi:
            await self.s.term.send(self._all(), self.s.ctx())
        else:
            await self.s.term.send("\n|11=== %s ===|07\n" % self.s.t("sysopchat.title.plain"), self.s.ctx())

    async def note(self, text: str) -> None:
        """Meldung (Ruf läuft, Sysop ist da, Gegenüber ist gegangen) in die Hinweiszeile."""
        self.status = text
        if self.ansi and self.fl is not None:
            await self.s.term.send(self._field(self.fl, "ST", "|14" + esc(text)) + self._cursor(), self.s.ctx())
        elif self.ansi:
            top = self.s.term.goto(1, self.y0) + self._top()
            await self.s.term.send(top + self.s.term.goto(1, self.s.term.height) + self._hint() + self._cursor(), self.s.ctx())
        else:
            await self.s.term.send("|14*** %s ***|07\n" % esc(text), self.s.ctx())

    async def apply(self, event: Event) -> None:
        kind, role = event[0], event[1]
        mine = role == self.role
        if not self.ansi:
            await self._apply_plain(event, mine)
            return
        pane = self.panes[role]
        if kind == "c":
            wrapped = pane.add(event[2])
            out = self._pane_out(role, only_current=not wrapped)
        elif kind == "b":
            pane.back()
            out = self._pane_out(role, only_current=True)
        else:                                                       # "n": Zeile abgeschickt
            pane.enter()
            out = self._pane_out(role)
        await self.s.term.send(out + self._cursor(), self.s.ctx())

    async def _apply_plain(self, event: Event, mine: bool) -> None:
        kind, role = event[0], event[1]
        if kind == "c":
            if not mine:
                self.partial[role] += event[2]
        elif kind == "b":
            if not mine:
                self.partial[role] = self.partial[role][:-1]
        else:
            if mine:
                await self.s.term.send("\n")
            else:
                text, self.partial[role] = self.partial[role], ""
                await self.s.term.send("%s[%s]|07 %s\n" % (self.color[role], esc(self.name(role)), esc(text)), self.s.ctx())

    async def end(self) -> None:
        await self.s.term.send("|07\n" if not self.ansi else "|CL|07", self.s.ctx())


# --- Ablauf ------------------------------------------------------------------------------------------------------

def _text(s, key: str, **kw) -> str:
    return s.t("sysopchat." + key, **kw)


async def _loop(s, call: Call, role: str) -> str:
    """Taste und Ereignisse bedienen, bis jemand aufhört. Liefert den Grund: me, other, timeout."""
    view = View(s, call, role)
    cfg = s.server.config
    q = call.queues[role]
    waiting = role == "user" and call.sysop is None
    if waiting and view.ansi:
        view.mode = "ring"
    await view.start()
    if view.mode != "ring":
        await view.note(_text(s, "msg.waiting") if waiting else _text(s, "msg.joined.you"))
    typed = ""
    key_task = asyncio.ensure_future(s.term.read_key())
    q_task = asyncio.ensure_future(q.get())
    try:
        while True:
            done, _ = await asyncio.wait({key_task, q_task}, timeout=1.0 if view.mode == "ring" else 15.0,
                                         return_when=asyncio.FIRST_COMPLETED)
            if role == "user" and call.sysop is None and time.time() - call.started > cfg.page_wait_minutes * 60:
                return "timeout"
            if q_task in done:
                event = q_task.result()
                q_task = asyncio.ensure_future(q.get())
                if event[0] == "end":
                    return "other" if event[1] != role else "me"
                if event[0] == "sys":
                    if view.mode == "ring":                     # jemand hat angenommen: jetzt der geteilte Bildschirm
                        view.mode = "split"
                        await view.start()
                    await view.note(_text(s, "msg." + event[1], name=esc(view.name("sysop" if event[1] == "joined" else "user"))))
                    continue
                await view.apply(event)
            if view.mode == "ring" and not done:
                await view.ring_tick()
                continue
            if key_task not in done:
                continue
            key = key_task.result()
            key_task = asyncio.ensure_future(s.term.read_key())
            pane = view.panes[role]
            if key == "ESC":
                return "me"
            if view.mode == "ring":                             # im Ruf-Fenster zählt nur Esc
                continue
            if key == "ENTER":
                typed = ""
                call.emit(("n", role))
            elif key == "BACKSPACE":
                if pane.cur if view.ansi else typed:
                    typed = typed[:-1]
                    call.emit(("b", role))
                    if not view.ansi:
                        await s.term.send("\b \b")
            elif len(key) == 1 and key.isprintable():
                typed += key
                if not view.ansi:
                    await s.term.send(esc(key))
                call.emit(("c", role, key))
    finally:
        for t in (key_task, q_task):
            t.cancel()
        await view.end()


async def _finish(s, call: Call, role: str, reason: str) -> None:
    other = "sysop" if role == "user" else "user"
    if reason != "other" and not call.ended:
        call.emit(("end", role))
    call.ended = True
    call.ended_at = time.time()
    if call.alerts is not None:
        call.alerts.cancel()
    _calls(s.server).pop(call.caller, None)
    if role == "user":
        s.server.sysopcalls_last[call.caller.user["handle"].lower()] = time.time()
    s.server.audit("sysop chat %s: %s (%s)" % (reason, call.caller.user["handle"],
                                               call.sysop.user["handle"] if call.sysop is not None else "-"))
    s.activity = "menu"
    try:
        await s.say("sysopchat.end." + ("timeout" if reason == "timeout" else "other" if reason == "other" else "me"))
    except Exception:                                           # Verbindung schon weg
        pass


async def call_sysop(s) -> None:
    """Der Anrufer ruft den Sysop und wartet im Chat-Fenster auf ihn."""
    server = s.server
    calls = _calls(server)
    cfg = server.config
    if s in calls:
        return
    if cfg.page_hours and s.level < 200 and not in_hours(cfg.page_hours, time.strftime("%H:%M")):
        return await s.say("chat.page.hours", hours=cfg.page_hours)
    if time.time() - server.sysopcalls_last.get(s.user["handle"].lower(), 0) < PAGE_PAUSE:
        return await s.say("chat.page.wait")
    from . import control
    if not sysops_online(server, s) and not control.panel_alive(server.base_dir):
        push.send(cfg, "missed", s.user, s.via)
        return await s.say("chat.page.none")
    push.send(cfg, "page", s.user, s.via)
    call = calls[s] = Call(s)
    _recent(server)[call.id] = call
    call.alerts = asyncio.ensure_future(_alert_loop(call))
    server.audit("sysop page: %s" % s.user["handle"])
    s.activity = "sysopchat"
    reason = "me"
    try:
        reason = await _loop(s, call, "user")
    finally:
        await _finish(s, call, "user", reason)


async def answer(s) -> None:
    """Der Sysop beantwortet einen Ruf."""
    server = s.server
    waiting = pending(server)
    if not waiting:
        return await s.say("sysopchat.none")
    call = waiting[0]
    if len(waiting) > 1:
        for n, c in enumerate(waiting, 1):
            await s.term.send("|14%d|07 %s |08(%d s)|07\n" % (n, esc(c.caller.user["handle"]), int(time.time() - c.started)))
        raw = (await s.prompt("sysopchat.which", 3)).strip()
        if not raw.isdigit() or not 1 <= int(raw) <= len(waiting):
            return
        call = waiting[int(raw) - 1]
        if call.sysop is not None or call.ended:
            return await s.say("sysopchat.none")
    call.sysop = s
    call.emit(("sys", "joined"))
    s.activity = "sysopchat"
    reason = "me"
    try:
        reason = await _loop(s, call, "sysop")
    finally:
        await _finish(s, call, "sysop", reason)


@action("sysopchat")
async def sysopchat(s, arg: str) -> None:
    """Menüpunkt: Anrufer rufen den Sysop, Sysops beantworten den Ruf."""
    if s.level >= 200:
        await answer(s)
    else:
        await call_sysop(s)
