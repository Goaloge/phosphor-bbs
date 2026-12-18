"""Bildschirme für Mehrspieler-Funktionen (Mixin für UI in spurlos.py)."""
import art
import balance
import engine
from term import pad


class SocialScreens:
    def ask_line(self, prompt, limit=40):
        self.term.send("\n " + art.WHITE + prompt + art.RESET)
        typed = ""
        while True:
            c = self.term.key()
            if len(c) > 1:
                continue
            if c == "\n":
                self.term.send("\n")
                return typed.strip()
            if c == "\x1b":
                self.term.send("\n")
                return ""
            if c in "\x08\x7f":
                if typed:
                    typed = typed[:-1]
                    self.term.send("\b \b")
            elif len(typed) < limit and c >= " ":
                typed += c
                self.term.send(c)

    def ask_amount(self, prompt):
        raw = self.ask_line(prompt, 7)
        return int(raw) if raw.isdigit() else 0

    # --- Post ----------------------------------------------------------------------------------
    def mail(self):
        while True:
            p = self.game.player(self.pid)
            box = self.game.inbox(self.pid)
            body = [""]
            if not box:
                body.append("  " + self.t("mail_none"))
            for i, m in enumerate(box, 1):
                mark = art.AMBER + "*" + art.RESET if not m["read"] else " "
                body.append("  %s%2d%s %s %-16s %s" % (art.AMBER, i, art.RESET, mark, m["from_name"][:16],
                                                       m["text"][:48]))
            self.screen(p, self.t("mail_title"), body, self.t("mail_keys"))
            typed = self.number(self.t("net_pick"), extra="sS")
            if not typed:
                return
            try:
                if typed in "sS":
                    to = self.ask_line(self.t("mail_to"), 20)
                    if to:
                        text = self.ask_line(self.t("mail_text"), balance.MAIL_LEN)
                        if text:
                            self.game.send_mail(self.pid, to, text)
                            self.message(self.t("mail_sent"), art.GREEN)
                elif 1 <= int(typed) <= len(box):
                    m = box[int(typed) - 1]
                    self.game.mark_read(self.pid, m["id"])
                    self.screen(p, self.t("mail_from", name=m["from_name"]), ["", "  " + m["text"][:70],
                                                                                "  " + m["text"][70:140],
                                                                                "  " + m["text"][140:]],
                                self.t("mail_read_keys"))
                    c = self.getkey()
                    if c == "x":
                        self.game.delete_mail(self.pid, m["id"])
                    elif c == "r":
                        self.mail_reply(m["from_name"])
            except engine.GameError as exc:
                self.err(exc)

    def mail_reply(self, name):
        text = self.ask_line(self.t("mail_text"), balance.MAIL_LEN)
        if text:
            self.game.send_mail(self.pid, name, text)
            self.message(self.t("mail_sent"), art.GREEN)

    # --- Funk ----------------------------------------------------------------------------------
    def funk(self):
        seen = -1
        while True:
            p = self.game.player(self.pid)
            lines = self.game.chat_lines(14)
            last = lines[-1]["id"] if lines else 0
            if last != seen:
                seen = last
                body = ["  %s%s%s: %s" % (art.CYAN, l["name"][:14], art.RESET, l["text"]) for l in lines] or [
                    "", "  " + self.t("funk_none")]
                self.screen(p, self.t("funk_title"), body, self.t("funk_keys"))
            c = self.term.key(timeout=2.5)
            if c is None:
                continue
            c = c.lower() if len(c) == 1 else c
            if c == "q":
                return
            if c == "s":
                text = self.ask_line(self.t("funk_say"), 70)
                if text:
                    try:
                        self.game.say(self.pid, text)
                    except engine.GameError as exc:
                        self.err(exc)
                seen = -1

    # --- Abwehr und Relais ---------------------------------------------------------------------
    def defense(self):
        keys = {"p": "pass", "f": "fire", "m": "mon", "e": "enc"}
        while True:
            p = self.game.player(self.pid)
            shield = p["comps"]["shield"]["lv"]
            top = balance.defense_max_level(shield)
            budget = balance.defense_budget(shield)
            used = sum(p["defense"].values())
            body = ["", "  " + self.t("def_text"), ""]
            for k, sec in keys.items():
                body.append("  %s[%s]%s %-16s %s  %s" % (art.AMBER, k.upper(), art.RESET, self.t("sec_" + sec),
                                                       art.bar(p["defense"].get(sec, 0), top, top, art.GREEN),
                                                       self.t("level", n=p["defense"].get(sec, 0))))
            body += ["", "  " + self.t("def_budget", used=used, budget=budget, top=top), "",
                     "  [R] %s: %s" % (self.t("relay_label"), art.GREEN + self.t("on") if p["relay"]
                                       else art.DARK + self.t("off")) + art.RESET,
                     "  " + art.DARK + self.t("relay_text") + art.RESET]
            self.screen(p, self.t("def_title"), body, self.t("def_keys"))
            c = self.getkey()
            if c == "q":
                return
            try:
                if c == "r":
                    self.game.set_relay(self.pid, not p["relay"])
                elif c in keys:
                    sec = keys[c]
                    cur = p["defense"].get(sec, 0)
                    new = cur + 1 if cur < top else (1 if sec == "pass" else 0)
                    d = dict(p["defense"])
                    d[sec] = new
                    self.game.set_defense(self.pid, d)
            except engine.GameError as exc:
                self.err(exc)

    # --- Team ----------------------------------------------------------------------------------
    def team(self):
        while True:
            p = self.game.player(self.pid)
            info = self.game.team_of(self.pid)
            body = [""]
            if info:
                body.append("  %s%s%s   %s" % (art.AMBER, info["name"], art.RESET, self.t("team_cash", n=info["cash"])))
                for m in info["members"]:
                    star = "*" if m["id"] == info["founder"] else " "
                    body.append("   %s %-20s %s %4d" % (star, m["name"][:20], self.t("team_rep"), m["rep"]))
                keys = self.t("team_keys")
            else:
                body.append("  " + self.t("team_none", cost=balance.TEAM_COST))
                for inv in self.game.invites_for(self.pid):
                    body.append("  %s[%d]%s %s" % (art.AMBER, inv["id"], art.RESET, self.t("team_invite", name=inv["name"])))
                keys = self.t("team_keys_no")
            body += ["", "  " + art.WHITE + self.t("team_top") + art.RESET]
            for t in self.game.team_ranking(4):
                body.append("   %-18s %s %d  %s" % (t["name"][:18], self.t("team_members"), t["members"], t["rep"]))
            self.screen(p, self.t("team_title"), body, keys)
            c = self.getkey()
            if c == "q":
                return
            try:
                if not info:
                    if c == "c":
                        name = self.ask_line(self.t("team_name"), 16)
                        if name:
                            self.game.create_team(self.pid, name)
                    elif c == "j":
                        raw = self.ask_line(self.t("team_join"), 4)
                        if raw.isdigit():
                            self.game.join(self.pid, int(raw))
                elif c == "e":
                    self.game.team_cash(self.pid, self.ask_amount(self.t("team_amount")))
                elif c == "a":
                    self.game.team_cash(self.pid, -self.ask_amount(self.t("team_amount")))
                elif c == "i":
                    name = self.ask_line(self.t("mail_to"), 20)
                    if name:
                        self.game.invite(self.pid, name)
                        self.message(self.t("team_invited"), art.GREEN)
                elif c == "l":
                    self.game.leave_team(self.pid)
            except engine.GameError as exc:
                self.err(exc)

    # --- Spielermarkt --------------------------------------------------------------------------
    def market(self):
        while True:
            p = self.game.player(self.pid)
            offers = self.game.market_list()
            body = [""]
            if not offers:
                body.append("  " + self.t("market_none"))
            for i, o in enumerate(offers[:10], 1):
                mine = art.GREEN + "*" + art.RESET if o["seller"] == self.pid else " "
                body.append("  %s%2d%s%s %-14s %s  %s" % (
                    art.AMBER, i, art.RESET, mine, self.t("d_" + o["item"]["kind"]),
                    self.server_name(o["item"]["server"]), art.WHITE + "%d Cr" % o["price"] + art.RESET))
            body += ["", "  " + art.DARK + self.t("market_hint", fee=int(balance.MARKET_FEE * 100)) + art.RESET]
            self.screen(p, self.t("market_title"), body, self.t("market_keys"))
            typed = self.number(self.t("net_pick"), extra="vVcC")
            if not typed:
                return
            try:
                if typed in "vV":
                    self.market_sell(p)
                elif typed in "cC":
                    n = self.ask_amount(self.t("market_cancel"))
                    if 1 <= n <= len(offers):
                        self.game.cancel_offer(self.pid, offers[n - 1]["id"])
                elif 1 <= int(typed) <= len(offers):
                    self.game.buy_offer(self.pid, offers[int(typed) - 1]["id"])
                    self.message(self.t("market_bought"), art.GREEN)
            except engine.GameError as exc:
                self.err(exc)

    def market_sell(self, p):
        items = p["data"][-10:]
        if not items:
            self.message(self.t("data_none"), art.RED)
            return
        for i, d in enumerate(items, 1):
            self.term.send("\n  %s%d%s %s %s" % (art.AMBER, i, art.RESET, self.t("d_" + d["kind"]),
                                                 self.server_name(d["server"])))
        n = self.ask_amount(self.t("market_which"))
        if 1 <= n <= len(items):
            price = self.ask_amount(self.t("market_price"))
            self.game.offer(self.pid, items[n - 1]["id"], price)

    # --- Angriff -------------------------------------------------------------------------------
    def targets_screen(self):
        while True:
            p = self.game.player(self.pid)
            rows = self.game.targets(self.pid, 12)
            body = [" " + art.DARK + self.t("target_head") + art.RESET]
            for i, r in enumerate(rows, 1):
                note = (art.DARK + self.t("target_safe") if r["protected"] else
                        art.GREEN + self.t("target_team") if r["mine"] else "") + art.RESET
                body.append("  %s%2d%s %-22s %-11s %4d  %s" % (art.AMBER, i, art.RESET, r["name"][:22],
                                                              self.t(engine.rank_key(r["rep"])), r["rep"], note))
            if not rows:
                body.append("  " + self.t("target_none"))
            self.screen(p, self.t("target_title"), body, self.t("target_keys"))
            typed = self.number(self.t("net_pick"))
            if not typed:
                return
            if 1 <= int(typed) <= len(rows):
                try:
                    self.attack_flow(p, rows[int(typed) - 1])
                    return
                except engine.GameError as exc:
                    self.err(exc)

    def attack_flow(self, p, target):
        net = p["comps"]["net"]["lv"]
        import world
        hops = self.choose_hops(p, 2, target["name"], None, world.max_hops(net))
        if hops is None:
            return
        p2, server, sec, tid, extras = self.game.begin_attack(self.pid, target["name"], list(range(hops)))
        result = self.hack_scene(p2, server, None, hops, extras, sec=sec)
        out = self.game.end_attack(self.pid, tid, result, hops)
        self.show_result(out)
