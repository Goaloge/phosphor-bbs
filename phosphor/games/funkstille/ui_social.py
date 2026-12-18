"""Bildschirme für Mitspieler: Funker, Postfach, Duelle."""
import time

import art
import engine
import social
from engine import GameError


class SocialScreens:
    def players(self):
        while True:
            rows = self.game.others(self.pid)
            lines = [""]
            for n, r in enumerate(rows, 1):
                lines.append("  %s[%d] %s%-16s %s%6d   %s%s" % (
                    art.CYAN, n, art.GREY, engine.clean(r["name"], 16), art.WHITE, r["reach"],
                    art.GREEN, self.t("live") if r["online"] else ""))
            if not rows:
                lines.append(" " + art.GREY + self.t("players_none"))
            self.screen(self.t("players_title"), lines, art.WHITE + self.t("players_prompt"))
            key = self.term.key()
            if key.upper() == "Q" or key in ("\x1b", "\n"):
                return
            if key in "123456789" and len(key) == 1 and int(key) <= len(rows):
                self._player_menu(rows[int(key) - 1])

    def _player_menu(self, other):
        name = engine.clean(other["name"], 16)
        self.screen(name, [""] + art.PACKAGE + ["", " " + art.GREY + self.t("player_actions")],
                    art.WHITE + self.t("choose"))
        key = self.term.key().upper()
        try:
            if key == "D":
                self.game.challenge(self.pid, other["id"])
                self.note("duel_sent", art.GREEN)
            elif key == "P":
                self.term.send("\n")
                amount = self.term.line(" " + self.t("amount"), 3)
                if not amount:
                    return
                if not (amount.isascii() and amount.isdigit()):
                    raise GameError("bad_amount")
                self.term.send("")
                note = self.term.line(" " + self.t("note"), social.NOTE_LEN)
                self.game.send_package(self.pid, other["id"], int(amount), note)
                self.note("package_sent", art.GREEN)
        except GameError as exc:
            self.note(str(exc), art.RED)

    def mailbox(self):
        rows = self.game.read_mail(self.pid)
        lines = [""]
        for m in rows:
            args = dict(m["args"])
            if "who" in args:
                args["who"] = engine.clean(args["who"], 16)
            if "note" in args:
                args["note"] = engine.clean(args["note"], social.NOTE_LEN)
            stamp = time.strftime("%d.%m" if self.lang == "de" else "%m/%d", time.localtime(m["at"]))
            text = self.t(m["key"], **args).strip()
            color = art.GREY if m["seen"] else art.WHITE
            lines.append(" %s%s %s%s" % (art.DIM, stamp, color, text[:72]))
            if text[72:]:
                lines.append("       " + color + text[72:144])
        if not rows:
            lines.append(" " + art.GREY + self.t("mail_empty"))
        self.screen(self.t("mail_title"), lines[:18])
        self.pause()

    def duels(self):
        while True:
            rows = self.game.open_duels(self.pid)[:9]
            lines = [""] + art.DUEL + ["", " " + art.DIM + self.t("duels_hint"), ""]
            for n, d in enumerate(rows, 1):
                lines.append("  %s[%d] %s%-16s %s%s" % (
                    art.CYAN, n, art.GREY, engine.clean(d["name"], 16),
                    art.GREEN if d["mine"] is None else art.DIM,
                    self.t("your_turn" if d["mine"] is None else "waiting")))
            if not rows:
                lines.append(" " + art.GREY + self.t("duels_none")[:76])
            self.screen(self.t("duels_title"), lines[:18], art.WHITE + self.t("players_prompt"))
            key = self.wait_for_change(lambda: self.game.open_duels(self.pid)[:9], rows)
            if key is None:
                continue
            if key.upper() == "Q" or key in ("\x1b", "\n"):
                return
            if len(key) == 1 and key in "123456789" and int(key) <= len(rows):
                duel = rows[int(key) - 1]
                if duel["mine"] is None:
                    try:
                        self._play_duel(duel)
                    except GameError as exc:
                        self.note(str(exc), art.RED)

    def _play_duel(self, duel):
        while True:
            code = self.game.start_duel(self.pid, duel["id"])
            lines = ["", " " + art.GREY + self.t("k_" + code["kind"]), "", "    " + art.GREEN + code["cipher"], ""]
            if code["kind"] == "morse":
                items = ["%s %-5s" % (c, m) for c, m in engine.MORSE.items()]
                lines += [" " + art.DIM + "  ".join(items[i:i + 8]) for i in range(0, len(items), 8)]
            self.screen("VS " + engine.clean(duel["name"], 16), lines)
            self.term.send("\n")
            text = self.term.line(" " + self.t("duel_prompt"), 12)
            if not text:
                return
            result, value = self.game.answer_duel(self.pid, duel["id"], text)
            if result == "wrong":
                self.note("wrong", art.RED, n=value)
                continue
            self.note("duel_time" if result == "ok" else "duel_lost_code",
                      art.GREEN if result == "ok" else art.RED, s=value)
            return self._await_duel(duel)

    def _await_duel(self, duel):
        """Ist der Gegner gerade da, wird live auf sein Ergebnis gewartet."""
        def still_open():
            return any(d["id"] == duel["id"] for d in self.game.open_duels(self.pid))

        def there():
            return any(o["id"] == duel["other"] for o in self.game.online())

        if not (still_open() and there()):
            return
        self.screen(self.t("duels_title"), [""] + art.DUEL + [
            "", " " + art.YELLOW + self.t("duel_wait", name=engine.clean(duel["name"], 16))[:76]])
        while still_open() and there():
            key = self.term.key(timeout=self.term.tick)
            if key and key.upper() in ("Q", "\x1b"):
                return
        if not still_open():
            self.note("new_mail", art.GREEN)
