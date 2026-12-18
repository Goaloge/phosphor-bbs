"""Funkstille - ein Door Game für Phosphor BBS. Liest DOOR.JSON, spricht über stdin/stdout.

    python funkstille.py [--data ORDNER] [--dir ORDNER-MIT-DOOR.JSON]
"""
import argparse
import codecs
import json
import os
import queue
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import art                                             # noqa: E402
import engine                                          # noqa: E402
import social                                          # noqa: E402
import texts                                           # noqa: E402
from ui_social import SocialScreens                    # noqa: E402
from ui_world import MapScreens                        # noqa: E402

ANSI_SEQ = re.compile(r"\x1b(\[[0-?]*[ -/]*[@-~]|O.)")
ASCII_MAP = str.maketrans({
    "ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss",
    "─": "-", "█": "#", "▀": "\"", "▄": "_", "░": ".", "▒": ":", "▓": "%", "·": "-", "τ": "T", "≈": "~", "│": "|", "─": "-", "┌": "+", "┐": "+", "└": "+", "┘": "+", "├": "+", "┤": "+", "┬": "+", "┴": "+", "┼": "+", "⌐": "-", "¬": "-"})


class Quit(Exception):
    pass


class Terminal:
    """Zeichenweise Ein-/Ausgabe. Das BBS läuft mit "echo": false, das Echo macht die Door selbst."""

    def __init__(self, encoding="utf8", ansi=True, read=None, write=None):
        self.ansi = ansi
        self.ascii = encoding == "ascii"
        self.idle = lambda: None
        self.tick = 3.0
        self._in = None
        self.decoder = codecs.getincrementaldecoder("cp437" if encoding == "cp437" else "utf-8")(errors="replace")
        self.queue = []
        self._read = read or (lambda: os.read(0, 1024))
        self._write = write or self._stdout

    @staticmethod
    def _stdout(data):
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()

    def send(self, text):
        if not self.ansi:
            text = ANSI_SEQ.sub("", text)
        if self.ascii:
            text = text.translate(ASCII_MAP)
        try:
            self._write(text.replace("\n", "\r\n").encode("utf-8", "replace"))
        except OSError:
            raise Quit()

    ARROWS = {"A": "UP", "B": "DOWN", "C": "RIGHT", "D": "LEFT"}

    def _pump(self):
        """Lesefaden: so kann die Door beim Warten auf eine Taste auch Neues anzeigen (auf allen Systemen)."""
        while True:
            try:
                data = self._read()
            except OSError:
                data = b""
            self._in.put(data)
            if not data:
                return

    def key(self, timeout=None):
        """Nächste Taste; None, wenn `timeout` Sekunden nichts kam."""
        if self._in is None:
            self._in = queue.Queue()
            threading.Thread(target=self._pump, daemon=True).start()
        waited = 0.0
        while not self.queue:
            step = self.tick if timeout is None else min(self.tick, timeout - waited)
            try:
                data = self._in.get(timeout=max(0.01, step))
            except queue.Empty:
                self.idle()
                waited += step
                if timeout is not None and waited >= timeout:
                    return None
                continue
            if not data:
                self._in.put(data)
                raise Quit()                           # Anrufer hat aufgelegt
            self._split(self.decoder.decode(data))
        return self.queue.pop(0)

    def _split(self, text):
        pos = 0
        for match in ANSI_SEQ.finditer(text):
            self.queue.extend(c for c in text[pos:match.start()] if c not in "\x00\r")
            arrow = self.ARROWS.get(match.group()[-1])
            if arrow:
                self.queue.append(arrow)
            pos = match.end()
        self.queue.extend(c for c in text[pos:] if c not in "\x00\r")

    def line(self, prompt, limit):
        self.send(art.WHITE + prompt + art.RESET)
        typed = ""
        while True:
            c = self.key()
            if len(c) > 1:
                continue                               # Pfeiltasten
            if c == "\n":
                self.send("\n")
                return typed.strip()
            if c == "\x1b":
                self.send("\n")
                return ""
            if c in "\x08\x7f":
                if typed:
                    typed = typed[:-1]
                    self.send("\b \b")
            elif len(typed) < limit and engine.clean("a%sa" % c, 3) == "a%sa" % c:
                typed += c
                self.send(c)


class UI(MapScreens, SocialScreens):
    def __init__(self, term, game, pid, name, lang):
        self.term, self.game, self.pid = term, game, pid
        self.lang = lang if lang in texts.T else "en"
        game.set_lang(self.lang)
        self.name = name
        self.notice = ""
        term.idle = lambda: game.heartbeat(pid)

    def t(self, key, **kw):
        value = texts.T[self.lang][key]
        return value.format(**kw) if isinstance(value, str) else value

    # ---- Ausgabe ----------------------------------------------------------------
    def screen(self, title, lines, prompt=""):
        """Ein Bildschirm: Kopf, Inhalt (max. 20 Zeilen), Meldung, Eingabezeile."""
        out = "\x1b[0m\x1b[2J\x1b[H" if self.term.ansi else "\n\n"
        head = art.HEADER + [art.YELLOW + " FUNKSTILLE " + art.GREY + "· " + title + art.RESET]
        body = head + lines
        if self.notice:
            body += ["", " " + self.notice + art.RESET]
            self.notice = ""
        self.term.send(out + "\n".join(body) + "\n" + (" " + prompt if prompt else ""))

    def pause(self):
        self.term.send(art.DIM + "\n " + self.t("press") + art.RESET)
        self.term.key()

    def note(self, key, color=art.YELLOW, **kw):
        self.notice = color + self.t(key, **kw)

    @staticmethod
    def item(key, text):
        return "  %s[%s]%s %s" % (art.CYAN, key, art.GREY, text)

    def wait_for_change(self, probe, known):
        """Auf eine Taste warten; None, sobald sich `probe()` ändert."""
        while True:
            key = self.term.key(timeout=self.term.tick)
            if key is not None or probe() != known:
                return key

    # ---- Ablauf -----------------------------------------------------------------
    def run(self):
        player, new, income = self.game.login(self.pid, self.name)
        self.game.heartbeat(self.pid)
        self.term.send(("\x1b[0m\x1b[2J\x1b[H" if self.term.ansi else "\n") + "\n".join(art.TITLE) + "\n\n " +
                       art.WHITE + self.t("subtitle") + art.RESET + "\n")
        self.pause()
        if new:
            self.screen("Hedda", [""] + [" " + art.GREY + s for s in self.t("intro")])
            self.pause()
        if income:
            self.note("income", art.GREEN, n=income)
        actions = {"A": self.scan, "D": self.decode, "K": self.map, "F": self.players, "T": self.duels,
                   "P": self.mailbox, "W": self.shop, "E": self.ether, "L": self.logbook, "R": self.ranking,
                   "H": self.help, "N": self.zero}
        while True:
            key = self.menu()
            if key in ("Q", "\x1b"):
                break
            if key in actions:
                try:
                    actions[key]()
                except engine.GameError as exc:
                    self.note(str(exc), art.RED)
        self.term.send("\n\n " + art.CYAN + self.t("bye") + art.RESET + "\n")

    def _menu_state(self):
        return (self.game.unread(self.pid), tuple(o["name"] for o in self.game.online()),
                self.game.network(), len(self.game.open_duels(self.pid)))

    def menu(self):
        while True:
            state = self._menu_state()
            self.draw_menu()
            while True:
                key = self.term.key(timeout=self.term.tick)
                if key is not None:
                    return key.upper()
                fresh = self._menu_state()
                if fresh != state:
                    if fresh[0] > state[0]:
                        self.note("new_mail", art.GREEN)
                    break

    def draw_menu(self):
        p = self.game.player(self.pid)
        pending = p["pending"]
        task = p["task"]
        goal = social.world.TASKS.get(task["kind"], 1) if task else 1
        job = (self.t("task_done") if task and task["done"] >= goal else
               self.t("task", what=self.t("task_" + task["kind"]), done=task["done"], goal=goal) if task else "")
        others = [engine.clean(o["name"], 16) for o in self.game.online() if o["id"] != self.pid]
        on_air = self.t("online", names=", ".join(others))[:76] if others else self.t("alone")
        mail = self.game.unread(self.pid)
        waiting = sum(1 for d in self.game.open_duels(self.pid) if d["mine"] is None)
        lines = [" " + art.WHITE + self.t("status", maxpower=engine.max_power(p), **{
            k: p[k] for k in ("power", "scrap", "reach", "relays")}),
            " " + art.DIM + self.t("network", n=self.game.network(),
                                   link=self.t("linked") if self.game.linked() else ""),
            " " + art.YELLOW + job,
            " " + (art.GREEN if others else art.DIM) + on_air, ""]
        left = [("A", self.t("m_scan"), art.GREY), ("K", self.t("m_map"), art.GREY),
                ("W", self.t("m_shop"), art.GREY), ("L", self.t("m_log", n=p["fragments"]), art.GREY),
                ("R", self.t("m_rank"), art.GREY), ("H", self.t("m_help"), art.GREY)]
        right = [("F", self.t("m_players"), art.GREY), ("T", self.t("m_duels", n=waiting),
                                                        art.GREEN if waiting else art.GREY),
                 ("P", self.t("m_mail", n=mail), art.GREEN if mail else art.GREY),
                 ("E", self.t("m_ether"), art.GREY)]
        if pending:
            ghost = pending["kind"] == "ghost"
            right.append(("D", self.t("m_ghost" if ghost else "m_decode"), art.MAGENTA if ghost else art.GREEN))
        if self.game.can_call(p):
            right.append(("N", self.t("m_zero"), art.YELLOW))
        right.append(("Q", self.t("m_quit"), art.GREY))
        for i in range(max(len(left), len(right))):
            row = ""
            if i < len(left):
                key, label, color = left[i]
                row = "  %s[%s] %s%-34s" % (art.CYAN, key, color, label[:34])
            else:
                row = " " * 40
            if i < len(right):
                key, label, color = right[i]
                row += "%s[%s] %s%s" % (art.CYAN, key, color, label[:32])
            lines.append(row)
        title = "%s, %s" % (engine.clean(self.name, 16), self.t("rank%d" % min(3, p["reach"] // 150)))
        self.screen(title, lines, art.WHITE + self.t("choose"))

    def scan(self):
        kind, value = self.game.scan(self.pid)
        if kind == "scrap":
            self.note("found_scrap", art.GREEN, n=value)
        elif kind == "ghost":
            self.note("found_ghost", art.MAGENTA)
            self.fight()
        else:
            self.note("found_" + kind, art.GREEN if kind == "signal" else art.GREY)

    def decode(self):
        while True:
            p = self.game.player(self.pid)
            sig = p["pending"]
            if not sig:
                return
            if sig["kind"] == "ghost":
                return self.fight()
            kind = sig["kind"]
            lines = ["", " " + art.GREY + self.t("k_" + kind), "", "    " + art.GREEN + sig["cipher"], ""]
            if kind == "morse":
                items = ["%s %-5s" % (c, m) for c, m in engine.MORSE.items()]
                lines += [" " + art.DIM + "  ".join(items[i:i + 8]) for i in range(0, len(items), 8)] + [""]
            if kind == "caesar" and p["decoder"] >= 2:
                lines.append(" " + art.YELLOW + self.t("k_caesar_hint", n=sig["shift"]))
            if p["decoder"]:
                shown = sig["plain"][:p["decoder"]]
                lines.append(" " + art.YELLOW + self.t("hint", s=shown + "..."))
            lines.append(" " + art.GREY + self.t("tries", n=sig["tries"], p=p["power"]))
            self.screen(self.t("sig_title", level=sig["level"]), lines)
            self.term.send("\n")
            text = self.term.line(" " + self.t("sig_prompt"), 30)
            if not text:
                return
            if text == "-":
                return self.game.discard(self.pid)
            result, value = self.game.answer(self.pid, text)
            if result == "wrong":
                self.note("wrong", art.RED, n=value)
                continue
            if result == "lost":
                self.note("lost", art.RED, s=value)
            else:
                scrap, reach, fragment = value
                self.note("ok", art.GREEN, scrap=scrap, reach=reach)
                if fragment is not None:
                    self.notice += "\n " + art.YELLOW + self.t("new_page")
            return

    def fight(self):
        while True:
            ghost = self.game.player(self.pid)["pending"]
            if not ghost or ghost["kind"] != "ghost":
                return
            self.screen(self.t("m_ghost"), [""] + art.GHOST + ["", " " + art.WHITE +
                                                               self.t("ghost_text", n=ghost["tries"])])
            self.term.send("\n")
            text = self.term.line(" " + self.t("ghost_prompt"), 2)
            if not text:
                return
            if not (text.isascii() and text.isdigit() and 1 <= int(text) <= engine.GHOST_RANGE):
                continue
            result, value, target = self.game.tune(self.pid, int(text))
            if result == "ok":
                return self.note("ghost_won", art.GREEN, n=value)
            if result == "lost":
                return self.note("ghost_lost", art.RED, n=value, t=target)
            self.note(result, art.MAGENTA)

    def shop(self):
        while True:
            p = self.game.player(self.pid)
            lines = ["", " " + art.GREY + self.t("shop", scrap=p["scrap"]), ""]
            for n, what in enumerate(engine.UPGRADES, 1):
                price = self.t("full") if p[what] >= engine.MAX_UPGRADE else "%d" % engine.upgrade_cost(p, what)
                lines.append(self.item(n, "%-40s %-10s %6s" % (
                    self.t("u_" + what), self.t("level", n=p[what]), price)))
            lines += ["", " " + art.DIM + self.t("back")]
            self.screen("Kupfer-Jo" if self.lang == "de" else "Copper Jo", lines, art.WHITE + self.t("choose"))
            key = self.term.key()
            if key.upper() == "Q" or key in "\x1b\n":
                return
            if key in ("1", "2", "3"):
                try:
                    self.game.upgrade(self.pid, engine.UPGRADES[int(key) - 1])
                    self.note("bought", art.GREEN)
                except engine.GameError as exc:
                    self.note(str(exc), art.RED)

    def ether(self):
        while True:
            rows = self.game.messages()
            lines = [""]
            for m in rows:
                lines.append(" %s%s %s%s%s: %s" % (
                    art.DIM, time.strftime("%d.%m" if self.lang == "de" else "%m/%d", time.localtime(m["at"])),
                    art.CYAN, engine.clean(m["name"], 16), art.GREY, engine.clean(m["text"], engine.MESSAGE_LEN)))
            if not rows:
                lines.append(" " + art.GREY + self.t("ether_empty"))
            lines += ["", " " + art.DIM + self.t("ether_keys")]
            self.screen("Äther" if self.lang == "de" else "Ether", lines, art.WHITE + self.t("choose"))
            key = self.wait_for_change(lambda: self.game.messages(), rows)
            if key is None:
                continue
            key = key.upper()
            if key in ("Q", "\x1b", "\n"):
                return
            if key == "S":
                self.term.send("\n")
                try:
                    if self.game.post(self.pid, self.term.line(" " + self.t("ether_prompt"), engine.MESSAGE_LEN)):
                        self.note("sent", art.GREEN)
                except engine.GameError as exc:
                    self.note(str(exc), art.RED)

    def logbook(self):
        page = 0
        while True:
            p = self.game.player(self.pid)
            found = texts.STORY[self.lang][:p["fragments"]]
            pages = max(1, (len(found) + 3) // 4)
            lines = [""]
            for n in range(page * 4, min(len(found), page * 4 + 4)):
                for i, part in enumerate(wrap(found[n], 70)):
                    lines.append(" %s%3s %s%s" % (art.YELLOW, "%d." % (n + 1) if not i else "", art.GREY, part))
                lines.append("")
            if not found:
                lines += [" " + art.GREY + self.t("log_empty"), ""]
            elif p["fragments"] < engine.FRAGMENTS and p["fragments"] >= 3 + p["relays"]:
                lines.append(" " + art.DIM + self.t("log_more"))
            lines.append(" " + art.DIM + self.t("log_keys" if pages > 1 else "back"))
            self.screen("%s %d/%d" % ("Logbuch" if self.lang == "de" else "Logbook", page + 1, pages),
                        lines, art.WHITE + self.t("choose"))
            key = self.term.key().upper()
            if key in ("Q", "\x1b"):
                return
            if key in ("W", "\n", " "):
                page = (page + 1) % pages

    def ranking(self):
        lines = ["", "     " + art.WHITE + self.t("rank_head"), ""]
        for n, r in enumerate(self.game.ranking(), 1):
            lines.append(" %s%2d. %s%-16s %s%11d %7d %7d %s%s" % (
                art.CYAN, n, art.GREY, engine.clean(r["name"], 16), art.WHITE, r["reach"], r["relays"],
                r["fragments"], art.YELLOW, "*" if r["won"] else ""))
        lines += ["", " " + art.DIM + self.t("rank_note")]
        self.screen(self.t("m_rank"), lines)
        self.pause()

    def help(self):
        self.screen(self.t("m_help"), [""] + [" " + art.GREY + s for s in self.t("help")])
        self.pause()

    def zero(self):
        if not self.game.can_call(self.game.player(self.pid)):
            return
        self.screen("NULLPUNKT" if self.lang == "de" else "ZERO POINT",
                    [""] + [" " + art.GREEN + s for s in self.t("zero_text")])
        self.term.send("\n")
        word = self.term.line(" " + self.t("zero_prompt"), 20)
        if not word:
            return
        if not self.game.call_zero(self.pid, word):
            return self.note("zero_wrong", art.RED)
        self.screen("73", [""] + art.SUNRISE + [""] + [" " + art.WHITE + s for s in self.t("won")])
        self.pause()


def wrap(text, width):
    lines = [""]
    for word in text.split():
        if lines[-1] and len(lines[-1]) + 1 + len(word) > width:
            lines.append(word)
        else:
            lines[-1] = (lines[-1] + " " + word).strip()
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description="Funkstille door game")
    parser.add_argument("--data", default=os.path.join(HERE, "data"), help="Ordner für den Spielstand")
    parser.add_argument("--dir", default=os.environ.get("PHOSPHOR_DIR", "."), help="Ordner mit DOOR.JSON")
    args = parser.parse_args(argv)
    info = {}
    try:
        # Phosphor schreibt die Drop-Dateien in CP437
        with open(os.path.join(args.dir, "DOOR.JSON"), encoding="cp437") as fh:
            info = json.load(fh)
    except (OSError, ValueError):
        pass
    name = str(info.get("handle") or os.environ.get("PHOSPHOR_USER") or "Gast")
    pid = str(info.get("user_id") or "name:" + name.lower())
    lang = str(info.get("lang") or os.environ.get("PHOSPHOR_LANG") or "de")
    term = Terminal(str(info.get("encoding") or "utf8"), bool(info.get("ansi", True)))
    os.makedirs(args.data, exist_ok=True)
    game = social.Social(os.path.join(args.data, "funkstille.db"))
    try:
        UI(term, game, pid, name, lang).run()
    except (Quit, KeyboardInterrupt):
        pass
    finally:
        try:
            game.leave(pid)
        finally:
            game.close()


if __name__ == "__main__":
    main()
