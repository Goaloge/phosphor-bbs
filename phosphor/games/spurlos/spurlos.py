"""Spurlos - ein Hacker-Door für Phosphor BBS. Liest DOOR.JSON, spricht über stdin/stdout.

    python spurlos.py [--data ORDNER] [--dir ORDNER-MIT-DOOR.JSON]
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import art                                              # noqa: E402
import balance                                          # noqa: E402
import engine                                           # noqa: E402
import scene as scenemod                                # noqa: E402
import season                                           # noqa: E402
import texts                                            # noqa: E402
import world                                            # noqa: E402
from term import Quit, Terminal, clip, pad              # noqa: E402
from ui_social import SocialScreens                     # noqa: E402

TOOL_KEYS = {"p": "pass", "f": "fire", "m": "mon", "e": "enc", "l": "logs"}


def fmt(n):
    return "{:,}".format(int(n)).replace(",", ".")


class UI(SocialScreens):
    def __init__(self, term, game, pid, name, lang, node="1", size=(80, 24)):
        self.term, self.game, self.pid, self.name, self.node = term, game, pid, name, node
        self.size = size
        self.deleted = False
        self.lang = lang if lang in texts.T else "en"
        self._beat = 0.0
        term.idle = self.beat

    def t(self, key, **kw):
        value = texts.T[self.lang].get(key) or texts.EN.get(key) or key
        return value.format(**kw) if kw and isinstance(value, str) else value

    def beat(self):
        if time.time() - self._beat > 20:
            self._beat = time.time()
            self.game.heartbeat(self.pid, self.name, self.node)

    # --- Zeichnen ------------------------------------------------------------------------------
    def put(self, lines, clear=True):
        text = (art.CLEAR if clear else art.HOME) + "".join(clip(l, 79) + art.EOL + "\n" for l in lines)
        self.term.send(text)

    def header(self, p):
        susp = p["suspicion"]
        color = art.GREEN if susp < 40 else (art.AMBER if susp < 70 else art.RED)
        left = " %s%s%s · %s" % (art.AMBER, p["name"], art.RESET, self.t(engine.rank_key(p["rep"])))
        right = "%s%s%s  %s%s %d" % (art.WHITE, self.t("status", credits=fmt(p["credits"]), actions=p["actions"]),
                                     art.RESET, art.bar(susp, 100, 8, color), art.RESET, susp)
        return [art.ORANGE + "SPURLOS" + art.RESET + left, " " + right]

    def screen(self, p, title, body, footer=""):
        lines = self.header(p) + art.box(title, body)
        while len(lines) < 23:
            lines.append("")
        lines.append(" " + art.DARK + footer + art.RESET)
        self.put(lines)

    def pause(self):
        self.term.send(art.DARK + " " + self.t("press") + art.RESET)
        self.term.key()

    def message(self, text, color=art.AMBER):
        self.term.send("\n " + color + text + art.RESET + "\n")
        c = self.term.key(timeout=1.5)
        if c is not None:
            self.term.queue.insert(0, c)                 # die Taste gehört schon zum nächsten Schritt

    def err(self, exc):
        self.message(self.t("e_" + exc.key, **exc.kw), art.RED)

    def getkey(self, timeout=None):
        c = self.term.key(timeout)
        return c.lower() if c is not None and len(c) == 1 else c

    def number(self, prompt, limit=2, extra=""):
        self.term.send(art.WHITE + " " + prompt + art.RESET)
        typed = ""
        while True:
            c = self.term.key()
            if extra and c in extra and not typed:
                return c
            if c == "\n":
                self.term.send("\n")
                return typed
            if c in ("\x1b", "q", "Q") and not typed:
                return ""
            if c in "\x08\x7f" and typed:
                typed = typed[:-1]
                self.term.send("\b \b")
            elif len(c) == 1 and c.isdigit() and len(typed) < limit:
                typed += c
                self.term.send(c)

    # --- Ablauf --------------------------------------------------------------------------------
    def title(self):
        """Titelbild mit ein paar Bildern Regen; jede Taste überspringt die Animation."""
        prompt = ["", "                        " + art.AMBER + self.t("title_press") + art.RESET]
        for frame in range(10):
            self.put(art.rain(frame) + art.TITLE + prompt)
            if self.term.key(timeout=0.18) is not None:
                return
        self.term.key()

    def run(self):
        self.title()
        if self.size[0] < 80 or self.size[1] < 24:
            self.put(["", " " + art.RED + self.t("small") + art.RESET, ""])
            self.pause()
        p = self.game.login(self.pid, self.name)
        self.name = p["name"]
        self.game.heartbeat(self.pid, self.name, self.node)
        info = self.game.needs_epilog(self.pid)
        if info:
            self.epilog(p, info)
        report = self.game.take_report(self.pid)
        if report:
            self.show_report(p, report)
        self.main_menu()
        self.put(["", " " + art.AMBER + self.t("del_done" if self.deleted else "bye") + art.RESET, ""])

    def show_report(self, p, report):
        body = [""]
        if any(e[0] == "raid" for e in report):
            for frame in range(6):                                    # Sirenenlicht
                flash = art.RAID if frame % 2 == 0 else [l.replace(art.RED, art.WHITE) for l in art.RAID]
                self.put(["", ""] + flash)
                if self.term.key(timeout=0.25) is not None:
                    break
            body += art.RAID + [""]
        for entry in report[-10:]:
            body.append("  " + self.report_line(entry[0], entry[1:]))
        self.screen(p, self.t("report_title"), body)
        self.pause()

    def report_line(self, kind, a):
        nobody = self.t("nobody")
        if kind == "expired":
            return self.t("rep_expired", n=self.server_name(a[0]))
        if kind == "attacked":
            return self.t("rep_attacked", n=a[0], who=a[1] or nobody)
        if kind == "caught":
            return self.t("rep_caught", who=a[0], n=a[1])
        if kind == "relay":
            return self.t("rep_relay", server=self.server_name(a[0]), who=a[1] or nobody)
        return self.t("rep_" + kind, n=a[0])

    def server_name(self, key):
        return key[1:] if key.startswith("@") else self.t("s_" + key)

    def main_menu(self):
        while True:
            self.game.heartbeat(self.pid, self.name, self.node)
            p = self.game.player(self.pid)
            if p["report"]:
                self.show_report(p, self.game.take_report(self.pid))
                p = self.game.player(self.pid)
            unread = self.game.unread(self.pid)
            post = self.t("menu_p") + ((" (%d)" % unread) if unread else "")
            items = [("w", self.t("menu_w")), ("a", self.t("menu_a")), ("n", self.t("menu_n")),
                     ("d", self.t("menu_d")), ("k", self.t("menu_k")), ("v", self.t("menu_v")),
                     ("t", self.t("menu_t")), ("m", self.t("menu_m")), ("f", self.t("menu_f")), ("p", post),
                     ("l", self.t("menu_l")), ("c", self.t("menu_c", state=self.t("on" if p["calm"] else "off"))),
                     ("b", self.t("menu_b")), ("e", self.t("menu_e")),
                     ("h", self.t("menu_h")), ("q", self.t("menu_q"))]
            half = (len(items) + 1) // 2
            body = [""]
            for i in range(half):
                row = ""
                for k, label in (items[i], items[i + half]) if i + half < len(items) else (items[i],):
                    cell = "   %s[%s]%s %s" % (art.AMBER if k != "p" or not unread else art.GREEN, k.upper(), art.RESET,
                                               label)
                    row += pad(cell, 38)
                body.append(row)
            body.append("")
            body.append("  " + art.AMBER + self.day_text() + art.RESET)
            body.append("  " + art.CYAN + self.season_text() + art.RESET)
            names = [n for n in self.game.online() if n != self.name]
            body.append("  " + art.GREEN + (self.t("online", names=", ".join(names[:6])) if names
                                              else self.t("online_none")) + art.RESET)
            for kind, who, server in self.game.news(3):
                body.append("   " + art.DARK + self.t("news_" + kind, name=who, server=self.server_name(server))
                            + art.RESET)
            self.screen(p, self.t("game"), body, self.t("prompt_key"))
            c = self.getkey(timeout=8)                                # ohne Taste zeichnet sich das Menü neu
            if c is None:
                continue
            if c == "q" or self.deleted:
                return
            actions = {"w": self.workshop, "a": self.board, "n": self.network, "d": self.data_screen,
                       "k": self.bar, "v": self.defense, "t": self.team, "m": self.market, "f": self.funk,
                       "p": self.mail, "l": self.ranking, "h": self.help, "b": self.campaigns, "e": self.hall}
            if c in actions:
                actions[c]()
            elif c == "c":
                self.game.set_calm(self.pid, not p["calm"])
            if self.deleted:
                return

    def season_text(self):
        s = self.game.season_info()
        if s["state"] == "ended":
            return self.t("season_thaw", n=s["no"], left=s.get("thaw_left", 0))
        frost = " " + self.t("season_frost") if s["frost"] else ""
        return self.t("season_line", n=s["no"], day=s["day"], days=s["days"], pages=s["pages"], goal=s["goal"]) + frost

    def campaigns(self):
        while True:
            p = self.game.player(self.pid)
            body = [""]
            keys = list(world.CAMPAIGNS)
            for i, key in enumerate(keys, 1):
                steps = world.CAMPAIGNS[key]
                step = p["campaign"].get(key, 0)
                done = step >= len(steps)
                body.append("  %s%d%s %s%-20s%s %s" % (art.AMBER, i, art.RESET, art.WHITE, self.t("camp_" + key), art.RESET,
                                                        art.bar(min(step, len(steps)), len(steps), len(steps), art.GREEN)))
                if done:
                    body.append("     " + art.GREEN + self.t("camp_done") + art.RESET)
                else:
                    skey, kind = steps[step]
                    body.append("     " + art.GREY + self.t("camp_%s_%d" % (key, step)) + art.RESET)
                    body.append("     " + art.DARK + self.t("camp_next", kind=self.t("k_" + kind),
                                                            server=self.server_name(skey),
                                                            diff=world.SERVERS[skey]["diff"]) + art.RESET)
            self.screen(p, self.t("camp_title"), body, self.t("camp_keys"))
            c = self.getkey()
            if c == "q":
                return
            if len(c) == 1 and c.isdigit() and 1 <= int(c) <= len(keys):
                try:
                    got = self.game.accept_campaign(self.pid, keys[int(c) - 1])
                    self.message(self.t("accepted", due=got["due"]), art.GREEN)
                except engine.GameError as exc:
                    self.err(exc)

    def hall(self):
        p = self.game.player(self.pid)
        body = [""]
        rows = self.game.hall()
        if not rows:
            body.append("  " + self.t("hall_none"))
        for r in rows:
            body.append("  %s%s %d: %s%s" % (art.AMBER, self.t("season_word"), r["season"],
                                              self.t("res_" + r["result"]), art.RESET))
            body.append("    " + self.t("hall_line", rep=r["rep"] or "-", earned=r["earned"] or "-",
                                       pages=r["pages"] or "-", team=r["team"] or "-"))
        self.screen(p, self.t("hall_title"), body, self.t("press"))
        self.term.key()

    def epilog(self, p, info):
        pic = art.EPILOG_SAVED if info["result"] == "saved" else art.EPILOG_SHUTDOWN
        h = self.game.hall()[0] if self.game.hall() else {}
        body = [""] + ["  " + l for l in pic] + ["", "  " + art.WHITE + self.t("res_" + info["result"]) + art.RESET,
                                                      "  " + self.t("epi_pages", n=info["pages"], goal=info["goal"]),
                                                      "  " + self.t("hall_line", rep=h.get("rep") or "-",
                                                                    earned=h.get("earned") or "-",
                                                                    pages=h.get("pages") or "-", team=h.get("team") or "-"),
                                                      "  " + art.DARK + self.t("epi_thaw", n=info.get("thaw_left", 0))
                                                      + art.RESET]
        self.screen(p, self.t("epi_title", n=info["no"]), body)
        self.pause()
        self.game.mark_epilog(self.pid)

    def day_text(self):
        ev = world.event_for(self.game.today())
        region = self.t("r_" + ev["region"]) if ev["region"] else ""
        return self.t("day_" + ev["kind"], region=region)

    # --- Werkstatt -----------------------------------------------------------------------------
    def workshop(self):
        while True:
            p = self.game.player(self.pid)
            total = sum(c["lv"] for c in p["comps"].values())
            body = ["  " + l + "   " + self.t("rig_label", n=total, max=balance.MAX_LEVEL * len(balance.COMPONENTS)) if i == 1
                    else "  " + l for i, l in enumerate(art.rig(total, balance.MAX_LEVEL * len(balance.COMPONENTS)))]
            body.append("")
            for i, key in enumerate(balance.COMPONENTS, 1):
                c = p["comps"][key]
                nxt = ("%d Cr" % self.game.price(balance.component_cost(c["lv"] + 1), key)
                       ) if c["lv"] < balance.MAX_LEVEL else "max"
                body.append("  %s%d%s %-16s %s %-9s %s %3d%%  %s" % (
                    art.AMBER, i, art.RESET, self.t("c_" + key), art.bar(c["lv"], balance.MAX_LEVEL, 10, art.GREEN),
                    self.t("level", n=c["lv"]), art.bar(c["cond"], 100, 5, art.CYAN), c["cond"],
                    art.DARK + "-> " + nxt + art.RESET))
            body.append("")
            owned = ", ".join("%s %d" % (self.t("t_" + k), v) for k, v in sorted(p["tools"].items()))
            body.append("  " + art.WHITE + self.t("work_tools") + ": " + art.RESET + owned)
            self.screen(p, self.t("work_title"), body, self.t("work_keys2"))
            c = self.getkey()
            if c == "q":
                return
            try:
                if len(c) == 1 and c in "123456":
                    key = balance.COMPONENTS[int(c) - 1]
                    n = self.game.buy_component(self.pid, key)
                    self.message(self.t("bought", what=self.t("c_" + key), n=n), art.GREEN)
                elif c == "b":
                    self.term.send("\n " + art.WHITE + self.t("build_pick") + art.RESET)
                    d = self.getkey()
                    if len(d) == 1 and d in "123456":
                        key = balance.COMPONENTS[int(d) - 1]
                        ok, lv = self.game.build_component(self.pid, key)
                        if ok:
                            self.message(self.t("build_ok", what=self.t("c_" + key), n=lv), art.GREEN)
                        else:
                            self.message(self.t("build_fail"), art.RED)
                elif c == "t":
                    self.tool_market()
                elif c == "r":
                    self.term.send("\n " + art.WHITE + self.t("repair_pick") + art.RESET)
                    d = self.getkey()
                    if len(d) == 1 and d in "123456":
                        self.game.repair(self.pid, balance.COMPONENTS[int(d) - 1])
                        self.message(self.t("repaired"), art.GREEN)
            except engine.GameError as exc:
                self.err(exc)

    def tool_market(self):
        while True:
            p = self.game.player(self.pid)
            body = [""]
            for i, key in enumerate(balance.TOOLS, 1):
                lv = p["tools"].get(key, 0)
                nxt = self.game.price(balance.tool_cost(lv + 1), key) if lv < balance.MAX_TOOL else 0
                have = self.t("level", n=lv) if lv else self.t("tool_none")
                body.append("  %s%d%s %-18s %-12s %s" % (art.AMBER, i, art.RESET, self.t("t_" + key), have,
                                                          art.DARK + ("-> %d Cr" % nxt if nxt else "max") + art.RESET))
                body.append("     " + art.DARK + self.t("td_" + key) + art.RESET)
            self.screen(p, self.t("tool_title"), body, self.t("tool_keys"))
            c = self.getkey()
            if c == "q":
                return
            if len(c) == 1 and c in "123456":
                key = balance.TOOLS[int(c) - 1]
                try:
                    n = self.game.buy_tool(self.pid, key)
                    self.message(self.t("bought", what=self.t("t_" + key), n=n), art.GREEN)
                except engine.GameError as exc:
                    self.err(exc)

    # --- Auftragsbrett -------------------------------------------------------------------------
    def contract_text(self, c):
        return self.t("contract_line", kind=self.t("k_" + c["kind"]), server=self.server_name(c["server"]),
                      diff=c["diff"], reward=c["reward"], rep=c["rep"])

    def board(self):
        while True:
            p = self.game.player(self.pid)
            body = [""]
            if not p["board"]:
                body.append("  " + self.t("board_empty"))
            for i, c in enumerate(p["board"], 1):
                body.append("  %s%d%s %s" % (art.AMBER, i, art.RESET, self.contract_text(c)))
            body += ["", "  " + art.WHITE + self.t("active_title", n=len(p["active"])) + art.RESET]
            if not p["active"]:
                body.append("   " + art.DARK + self.t("active_none") + art.RESET)
            for c in p["active"]:
                body.append("   * %s  (%s)" % (self.contract_text(c), c["due"]))
            self.screen(p, self.t("board_title"), body, self.t("board_keys"))
            c = self.getkey()
            if c == "q":
                return
            if len(c) == 1 and c.isdigit() and 1 <= int(c) <= len(p["board"]):
                try:
                    got = self.game.accept(self.pid, p["board"][int(c) - 1]["id"])
                    self.message(self.t("accepted", due=got["due"]), art.GREEN)
                except engine.GameError as exc:
                    self.err(exc)

    # --- Netz ----------------------------------------------------------------------------------
    def network(self):
        order = [s for r in world.REGIONS for s in r[2]]
        page, per = 0, 3
        pages = (len(world.REGIONS) + per - 1) // per
        while True:
            p = self.game.player(self.pid)
            net = p["comps"]["net"]["lv"]
            mine = {c["server"] for c in p["active"]}
            body = []
            n = sum(len(r[2]) for r in world.REGIONS[:page * per])
            for rkey, need, items in world.REGIONS[page * per:(page + 1) * per]:
                body.append("  " + art.CYAN + self.t("r_" + rkey) + art.RESET
                            + (art.DARK + "  (" + self.t("net_need", n=need) + ")" + art.RESET if net < need else ""))
                for pair in (items[:2], items[2:]):
                    row = ""
                    for skey, diff in pair:
                        n += 1
                        col = art.AMBER if net >= need else art.DARK
                        star = art.GREEN + "*" if skey in mine else " "
                        row += "%s%2d%s %-22s%s%s%d%s    " % (col, n, art.GREY, self.server_name(skey), star,
                                                              art.GREY, diff, art.RESET)
                    body.append("   " + row)
                body.append("")
            body += ["  " + art.DARK + "* = " + self.t("net_contract") + "   " + self.t("net_page", a=page + 1, b=pages)
                     + art.RESET]
            self.screen(p, self.t("net_title"), body, self.t("net_keys"))
            typed = self.number(self.t("net_pick"), extra="<>,.mM")
            if not typed:
                return
            if typed in "mM":
                self.net_map(p)
            elif typed in ">.":
                page = (page + 1) % pages
            elif typed in "<,":
                page = (page - 1) % pages
            elif 1 <= int(typed) <= len(order):
                self.server_screen(order[int(typed) - 1][0])

    def net_map(self, p):
        """Karte des Netzes: 6 Regionen, Verbindungen, Reichweite, Tagesereignis."""
        net = p["comps"]["net"]["lv"]
        ev = world.event_for(self.game.today())
        cells = []
        for rkey, need, items in world.REGIONS:
            diffs = [d for _, d in items]
            open_ = net >= need
            event = self.t("map_ev_" + ev["kind"]) if ev["region"] == rkey else ""
            cells.append(art.region_cell(
                self.t("r_" + rkey), self.t("map_servers", n=len(items), a=min(diffs), b=max(diffs)),
                self.t("map_open") if open_ else self.t("map_need", n=need), event,
                art.CYAN if open_ else art.DARK))
        link = art.DARK + "══" + art.RESET
        body = []
        for row in (cells[0:3], cells[3:6]):
            for i in range(6):
                body.append(" " + (link if i == 2 else "  ").join(c[i] for c in row))
            body.append(" " + art.DARK + "    ║" + " " * 21 + "║" + " " * 21 + "║" + art.RESET if row is cells[0:3] else "")
        body.append(" " + art.GREEN + self.t("map_you", n=net) + art.RESET)
        self.screen(p, self.t("map_title"), body, self.t("map_keys"))
        self.term.key()

    def sec_lines(self, p, skey):
        info = p["knowledge"].get(skey)
        if info is None:
            return ["   " + art.DARK + self.t("srv_unknown") + art.RESET]
        return ["   %-16s %s  %s(%s)%s" % (self.t("sec_" + k), self.t("level", n=v), art.DARK,
                                          self.t("src_" + info["src"]), art.RESET) for k, v in info["sec"].items()]

    def server_screen(self, skey):
        s = world.SERVERS[skey]
        while True:
            p = self.game.player(self.pid)
            contract = next((c for c in p["active"] if c["server"] == skey), None)
            body = ["", "  " + art.WHITE + self.t("srv_info", region=self.t("r_" + s["region"]), diff=s["diff"])
                    + art.RESET]
            if contract:
                body.append("  " + art.GREEN + self.t("plan_contract", kind=self.t("k_" + contract["kind"]),
                                                        reward=contract["reward"]) + art.RESET)
            body += ["", "  " + self.t("srv_sec")] + self.sec_lines(p, skey)
            self.screen(p, self.t("srv_title", name=self.server_name(skey)), body,
                        self.t("srv_keys", cost=balance.SCENE_COST))
            c = self.getkey()
            if c == "q":
                return
            try:
                if c == "p":
                    self.game.probe(self.pid, skey)
                elif c == "h":
                    if self.plan_and_hack(p, s, contract):
                        return
            except engine.GameError as exc:
                self.err(exc)

    def choose_hops(self, p, diff, label, contract, top):
        """Verbindung planen: Anzahl Relais wählen. Gibt sie zurück oder None bei Abbruch."""
        hops = min(2, top)
        while True:
            per = balance.trace_seconds_per_hop(diff, p["suspicion"], p["calm"])
            body = ["", "  " + self.t("plan_chain", max=top, n=hops, fee=hops * balance.HOP_FEE,
                                      secs=int(per * (hops + 1)))]
            if contract:
                body.append("  " + art.GREY + self.t("plan_contract", kind=self.t("k_" + contract["kind"]),
                                                     reward=contract["reward"]) + art.RESET)
            else:
                body.append("  " + self.t("plan_free"))
            chain = " ".join("[%s%d]" % (self.t("relay_names")[:1], i + 1) for i in range(hops))
            body += ["", "  %s%s%s > %s > %s%s%s" % (art.GREEN, self.t("you"), art.RESET, chain or "-",
                                                      art.RED, label, art.RESET),
                     "", "  " + art.DARK + self.t("plan_hint") + art.RESET]
            self.screen(p, self.t("plan_title"), body)
            c = self.term.key()
            if c in ("q", "Q", "\x1b"):
                return None
            if len(c) == 1 and c.isdigit():
                hops = min(int(c), top)
            elif c == "\n":
                return hops

    def plan_and_hack(self, p, s, contract):
        net = p["comps"]["net"]["lv"]
        if net < s["need"]:
            raise engine.GameError("noreach")
        hops = self.choose_hops(p, s["diff"], self.server_name(s["key"]), contract, world.max_hops(net))
        if hops is None:
            return False
        p2, s2, contract, extras = self.game.begin_hack(self.pid, s["key"], list(range(hops)))
        result = self.hack_scene(p2, s2, contract, hops, extras)
        out = self.game.end_hack(self.pid, s["key"], result, hops)
        self.show_result(out)
        return True

    # --- Hack-Szene ----------------------------------------------------------------------------
    def hack_scene(self, p, server, contract, hops, extras=None, sec=None):
        extras = extras or {}
        kind = contract["kind"] if contract else "steal"
        sc = scenemod.Scene(server, kind, p["tools"], p["comps"], hops, p["suspicion"], bool(p["calm"]), time.time(),
                              extras.get("factor", 1.0), extras.get("login", False), sec)
        feed = [art.GREEN + self.t("ev_login") + art.RESET] if extras.get("login") else []
        self.term.idle = lambda: None
        self.term.tick = 0.25
        self.put([])
        try:
            while not sc.finished:
                sc.tick(time.time())
                feed += [self.event_text(ev) for ev in sc.events]
                sc.events = []
                feed = feed[-3:]
                self.put(self.scene_lines(p, sc, feed), clear=False)
                if sc.finished:
                    break
                c = self.term.key(timeout=0.5)
                if c is None:
                    continue
                c = c.lower() if len(c) == 1 else c
                why = None
                if c in TOOL_KEYS:
                    why = sc.start_tool(TOOL_KEYS[c], time.time())
                elif c == "a":
                    why = sc.act(time.time())
                elif c == "n":
                    if sc.state.get("pass") == "locked":
                        self.riddle(sc)
                    else:
                        why = "busy"
                elif c == "k":
                    sc.cut(time.time())
                elif c == "x":
                    sc.disconnect()
                if why:
                    feed.append(art.RED + self.t("ev_" + why) + art.RESET)
        finally:
            self.term.tick = 3.0
            self.term.idle = self.beat
        if sc.busted:
            self.put(self.scene_lines(p, sc, [art.RED + self.t("ev_busted") + art.RESET]), clear=False)
            self.term.key(timeout=1.5)
        return sc.result()

    def riddle(self, sc):
        """Mini-Rätsel: Ziffernmuster merken und eintippen. Richtig = Passwort offen, falsch = Zeitverlust."""
        rng = self.game.rng
        length = min(6, 3 + max(1, sc.sec["pass"] // 2))
        seq = [str(rng.randint(1, 9)) for _ in range(length)]
        show = [art.AMBER + self.t("riddle_show", seq=" ".join(seq)) + art.RESET]
        self.put(self.scene_lines(self.game.player(self.pid), sc, show), clear=False)
        self.term.key(timeout=0.8 + 0.5 * length)
        ask = [art.WHITE + self.t("riddle_ask", n=length) + art.RESET]
        self.put(self.scene_lines(self.game.player(self.pid), sc, ask), clear=False)
        typed = []
        while len(typed) < length:
            c = self.term.key(timeout=12)
            if c is None or c in ("q", "\x1b"):
                break
            if len(c) == 1 and c.isdigit():
                typed.append(c)
        sc.tick(time.time())
        if typed == seq:
            sc.force_open("pass")
        else:
            sc.penalty(8.0)

    def event_text(self, ev):
        if ev.startswith("open:"):
            return art.GREEN + self.t("ev_open", what=self.t("sec_" + ev[5:])) + art.RESET
        color = art.RED if ev in ("alarm", "busted", "riddle_fail") else art.AMBER
        return color + self.t("ev_" + ev) + art.RESET

    def scene_lines(self, p, sc, feed):
        now = sc.last
        srv = self.server_name(sc.server["key"])
        traced = sc.traced_hops()
        cells = ["%s%s%s" % (art.GREEN, self.t("you"), art.RESET)]
        for i in range(sc.chain_len):
            hot = (sc.hops - i - 1) < traced                 # der Verfolger läuft vom Ziel zum Spieler
            cells.append("%s[%s%d]%s" % (art.RED if hot else art.CYAN, self.t("relay_names")[:1], i + 1, art.RESET))
        cells.append("%s%s%s" % (art.AMBER, srv, art.RESET))
        frac = sc.trace_fraction()
        tcolor = art.GREEN if frac < 0.5 else (art.AMBER if frac < 0.8 else art.RED)
        mon = ""
        if "mon" in sc.sec:
            mon = art.GREEN + self.t("monitor_quiet") if now < sc.pause_until else art.RED + self.t("monitor_on")
        elif sc.traced_started:
            mon = art.RED + self.t("ev_alarm")
        body = ["", " %s: %s" % (self.t("chain"), (art.DARK + " > " + art.RESET).join(cells)),
                " %-15s %s %3d%%  %s" % (self.t("trace"), art.bar(frac, 1, 24, tcolor), int(frac * 100),
                                         self.t("traced_hops", n=traced, m=sc.hops)),
                " " + " " * 15 + " " + mon + art.RESET, ""]
        for k in sc.sec:
            st = sc.state[k]
            extra = "%3.0f s" % max(0.0, sc.running[k] - now) if st == "running" else ""
            color = art.GREEN if st == "open" else (art.AMBER if st == "running" else art.GREY)
            warn = art.RED + " !" + art.RESET if st == "locked" and sc.tools.get(k, 0) < sc.sec[k] else ""
            body.append(" %s[%s]%s %-16s %-9s %s%-9s%s %s%s" % (
                art.AMBER, k[0].upper(), art.RESET, self.t("sec_" + k), self.t("level", n=sc.sec[k]), color,
                self.t("st_" + st), art.RESET, extra, warn))
        if sc.can_act():
            act = art.GREEN + self.t("act_ready")
        elif "act" in sc.running:
            act = art.AMBER + self.t("act_run") + " %.0f s" % max(0.0, sc.running["act"] - now)
        elif sc.acted:
            act = art.GREEN + self.t("act_done")
        else:
            act = art.DARK + self.t("act_wait")
        body.append(" %s[A]%s %-16s %s%s" % (art.AMBER, art.RESET, self.t("action_label"), act, art.RESET))
        logline = "%s: %d" % (self.t("logs_label"), sc.logs)
        if "logs" in sc.running:
            logline += "  " + art.AMBER + self.t("logs_run") + art.RESET
        body += ["", " " + logline, " " + self.t("slots", used=len(sc.running), total=sc.slots), ""]
        body += [" " + f for f in feed[-3:]]
        lines = self.header(p) + art.box(self.t("srv_title", name=srv), body)
        while len(lines) < 23:
            lines.append("")
        lines.append(" " + art.DARK + self.t("scene_keys") + art.RESET)
        return lines[:24]

    def show_result(self, out):
        p = self.game.player(self.pid)
        body = [""] + art.BUSTED if out["busted"] else [""] + art.CLEAN
        body.append("")
        if out["busted"]:
            body += ["  " + art.RED + self.t("res_busted") + art.RESET,
                     "  " + self.t("res_fine", n=out["fine"], rep=out["rep"])]
        else:
            body.append("  " + art.GREEN + self.t("res_ok") + art.RESET)
            if out["contract"]:
                body.append("  " + self.t("res_done", n=out["credits"], rep=out["rep"]))
                if out.get("pages"):
                    body.append("  " + art.CYAN + self.t("res_pages", n=out["pages"]) + art.RESET)
            elif out["credits"]:
                body.append("  " + self.t("res_loot", n=out["credits"]))
            else:
                body.append("  " + self.t("res_noact"))
            if out["open_logs"]:
                body.append("  " + art.RED + self.t("res_logs", n=out["open_logs"]) + art.RESET)
        if out.get("gained"):
            body.append("  " + art.CYAN + self.t("res_gained", kinds=", ".join(self.t("d_" + k) for k in out["gained"]))
                        + art.RESET)
        body.append("  " + self.t("res_susp", n=out["suspicion"]))
        self.screen(p, self.t("res_title"), body)
        self.pause()

    # --- Daten und Kneipe ----------------------------------------------------------------------
    def data_screen(self):
        while True:
            p = self.game.player(self.pid)
            items = p["data"][-12:]
            body = [""]
            if not items:
                body.append("  " + self.t("data_none"))
            for i, d in enumerate(items, 1):
                body.append("  %s%2d%s %s" % (art.AMBER, i, art.RESET, self.t(
                    "data_line", kind=self.t("d_" + d["kind"]), server=self.server_name(d["server"]),
                    value=self.game.data_value(d), exp=d["exp"])))
            body += ["", "  " + art.DARK + self.t("data_hint") + art.RESET,
                     "  " + self.t("data_cap", n=len(p["data"]), max=balance.storage(p["comps"]["disk"]["lv"]))]
            self.screen(p, self.t("data_title"), body, self.t("data_keys"))
            typed = self.number(self.t("net_pick"))
            if not typed:
                return
            if 1 <= int(typed) <= len(items):
                try:
                    value = self.game.sell_data(self.pid, items[int(typed) - 1]["id"])
                    self.message(self.t("data_sold", n=value), art.GREEN)
                except engine.GameError as exc:
                    self.err(exc)

    def bar(self):
        last = []
        while True:
            p = self.game.player(self.pid)
            free = world.event_for(self.game.today())["kind"] == "rumors"
            body = [""] + ["  " + l for l in art.BAR] + ["", "  " + self.t("bar_text"),
                                                          "  " + art.DARK + self.t("rumor_note") + art.RESET, ""] + last
            self.screen(p, self.t("bar_title"), body,
                        self.t("bar_keys", cost=0 if free else balance.RUMOR_COST))
            c = self.getkey()
            if c == "q":
                return
            if c == "1":
                try:
                    skey, sec = self.game.buy_rumor(self.pid)
                    last = ["  " + art.CYAN + self.t("rumor_got", server=self.server_name(skey)) + art.RESET] + [
                        "   %-16s %s" % (self.t("sec_" + k), self.t("level", n=v)) for k, v in sec.items()]
                except engine.GameError as exc:
                    self.err(exc)

    # --- Rangliste und Hilfe -------------------------------------------------------------------
    def ranking(self):
        p = self.game.player(self.pid)
        body = [" " + art.DARK + self.t("rank_head") + art.RESET]
        for i, r in enumerate(self.game.ranking(14), 1):
            mark = art.GREEN + "●" + art.RESET if r["online"] else " "
            color = art.WHITE if r["name"] == p["name"] else art.GREY
            body.append(" %s%2d  %-22s %-11s %4d  %5d  %6d %s" % (
                color, i, r["name"][:22], self.t(engine.rank_key(r["rep"])), r["rep"], r["done"], r["busted"], mark)
                + art.RESET)
        self.screen(p, self.t("rank_title"), body, self.t("rank_keys"))
        if self.getkey() == "a":
            self.targets_screen()

    def help(self):
        page = 1
        while True:
            p = self.game.player(self.pid)
            key = {1: ("help_title", "help"), 2: ("help2_title", "help2"), 3: ("help3_title", "help3")}[page]
            self.screen(p, self.t(key[0]), [""] + [" " + l for l in self.t(key[1])], self.t("help_keys"))
            c = self.getkey()
            if c == "q":
                return
            if len(c) == 1 and c in "123":
                page = int(c)
            elif c == "d":
                self.my_data()
            elif c == "x":
                self.delete_account()
                if self.deleted:
                    return

    def my_data(self):
        p = self.game.player(self.pid)
        counts = self.game.my_counts(self.pid)
        body = ["", "  " + self.t("my_stored", **counts), "  " + self.t("my_none"), "",
                "  %-14s %s" % ("Handle:", p["name"]), "  %-14s %d" % ("Cr:", p["credits"]),
                "  %-14s %d" % ("Rep:", p["rep"])]
        self.screen(p, self.t("my_title"), body, self.t("press"))
        self.term.key()

    def delete_account(self):
        word = self.t("del_word")
        typed = self.ask_line(self.t("del_ask", word=word), 12)
        if typed.upper() == word:
            self.game.delete_player(self.pid)
            self.deleted = True
        else:
            self.message(self.t("del_abort"))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Spurlos door game")
    parser.add_argument("--data", default=os.path.join(HERE, "data"), help="Ordner für den Spielstand")
    parser.add_argument("--dir", default=os.environ.get("PHOSPHOR_DIR", "."), help="Ordner mit DOOR.JSON")
    parser.add_argument("--admin", nargs="+", metavar="BEFEHL", help="Sysop-Werkzeug (siehe admin.py)")
    args = parser.parse_args(argv)
    if args.admin:
        import admin
        os.makedirs(args.data, exist_ok=True)
        game = season.Season(os.path.join(args.data, "spurlos.db"))
        try:
            print(admin.run(game, args.admin))
        finally:
            game.close()
        return
    info = {}
    try:
        with open(os.path.join(args.dir, "DOOR.JSON"), encoding="cp437") as fh:
            info = json.load(fh)
    except (OSError, ValueError):
        pass
    name = str(info.get("handle") or os.environ.get("PHOSPHOR_USER") or "Gast")
    pid = engine.player_id(str(info.get("user_id") or name))
    lang = str(info.get("lang") or os.environ.get("PHOSPHOR_LANG") or "de")
    node = str(info.get("node") or os.environ.get("PHOSPHOR_NODE") or "1")
    term = Terminal(str(info.get("encoding") or "utf8"), bool(info.get("ansi", True)))
    os.makedirs(args.data, exist_ok=True)
    game = season.Season(os.path.join(args.data, "spurlos.db"))
    try:
        ui = UI(term, game, pid, name, lang, node,
                (int(info.get("width") or 80), int(info.get("height") or 24)))
        if not game.sole_session(pid, node):
            term.send("\n " + ui.t("busy_node") + "\n")
        else:
            ui.run()
    except (Quit, KeyboardInterrupt):
        pass
    finally:
        try:
            game.leave(pid)
        finally:
            game.close()


if __name__ == "__main__":
    main()
