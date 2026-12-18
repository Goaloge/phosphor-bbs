"""Bildschirm der Karte."""
import art
import engine
import world
from engine import GameError

MOVES = {"W": (0, -1), "S": (0, 1), "A": (-1, 0), "D": (1, 0),
         "UP": (0, -1), "DOWN": (0, 1), "LEFT": (-1, 0), "RIGHT": (1, 0)}
SYMBOLS = {"p": ("\x1b[0;32m", "·"), "f": ("\x1b[0;32m", "τ"), "w": ("\x1b[1;34m", "≈"),
           "r": ("\x1b[0;37m", "▒"), "c": ("\x1b[0;33m", "█"), "m": ("\x1b[1;37m", "^")}


class MapScreens:
    def map_lines(self, p):
        relays, jammer = self.game.relays(), self.game.jammer()
        seen = self.game.explored(p) | {world.HQ}
        others = {(o["x"], o["y"]) for o in self.game.online() if o["id"] != self.pid}
        here, boss = (p["x"], p["y"]), (jammer["x"], jammer["y"])
        lines = [art.DIM + " ┌" + "─" * (world.WIDTH * 3) + "┐"]
        for y in range(world.HEIGHT):
            row = art.DIM + " │"
            for x in range(world.WIDTH):
                pos = (x, y)
                if pos == here:
                    cell = art.WHITE + "@"
                elif pos in others:
                    cell = art.MAGENTA + "&"
                elif pos == boss:
                    cell = art.RED + "X"
                elif pos == world.HQ:
                    cell = art.YELLOW + "H"
                elif pos == world.ZERO:
                    cell = art.CYAN + "0"
                elif pos in relays:
                    cell = (art.YELLOW if relays[pos] == self.pid else art.GREEN) + "Y"
                elif pos in seen or any(world.distance(pos, r) <= 1 for r in relays):
                    color, char = SYMBOLS[world.TERRAIN[y][x]]
                    cell = color + char
                else:
                    cell = art.DIM + "░"
                row += " " + cell + " "
            lines.append(row + art.DIM + "│")
        lines.append(art.DIM + " └" + "─" * (world.WIDTH * 3) + "┘")

        terrain = world.TERRAIN[p["y"]][p["x"]]
        if here == world.HQ:
            picture = art.BUNKER
        elif world.distance(here, boss) <= world.RANGE:
            picture = art.JAMMER
        else:
            picture = art.SCENES[terrain]
        side = [art.WHITE + self.t("t_" + terrain)] + list(picture[:6])
        side += [""] * (7 - len(side))
        if here in relays:
            side.append(art.GREEN + self.t("relay_here", who=engine.clean(self.game._name(relays[here]), 12)))
        elif not self.game.build_problem(p, relays, jammer):
            side.append(art.YELLOW + self.t("relay_price", cost=engine.relay_cost(p)))
        side += [""] * (8 - len(side))
        filled = -(-jammer["hp"] * 16 // jammer["max"])
        side += [art.RED + self.t("jammer_info", level=jammer["level"]),
                 art.RED + "█" * filled + art.DIM + "░" * (16 - filled) + " %d" % jammer["hp"]]
        return [line + " " + extra + art.RESET for line, extra in zip(lines, side)]

    def map(self):
        while True:
            p = self.game.player(self.pid)
            if p["pending"] and p["pending"]["kind"] == "ghost":
                self.fight()
                p = self.game.player(self.pid)
            lines = self.map_lines(p) + [
                " " + art.WHITE + self.t("pos", x=p["x"], y=p["y"], power=p["power"]),
                " " + art.DIM + self.t("map_legend"), " " + art.DIM + self.t("map_keys")]
            self.screen(self.t("map_title"), lines)
            state = self._map_state()
            key = self.wait_for_change(self._map_state, state)
            if key is None:
                continue                                  # Mitspieler haben sich bewegt
            key = key.upper()
            if key in ("Q", "\x1b"):
                return
            try:
                self._map_key(key)
            except GameError as exc:
                self.note(str(exc), art.RED)

    def _map_state(self):
        return (self.game.relays(), self.game.jammer()["hp"],
                sorted((o["x"], o["y"]) for o in self.game.online() if o["id"] != self.pid))

    def _map_key(self, key):
        if key in MOVES:
            kind, value = self.game.move(self.pid, *MOVES[key])
            if kind == "ghost":
                self.note("ev_ghost", art.MAGENTA)
                self.fight()
            elif kind != "moved":
                self.note("ev_" + kind, art.GREY if kind == "nothing" else art.GREEN, n=value)
        elif key == "C":
            self.game.go_home(self.pid)
        elif key == "B":
            count = self.game.build_relay(self.pid)
            self.screen(self.t("map_title"), [""] + art.RELAY + ["", " " + art.GREEN +
                                                               self.t("relay_built", n=count)]
                        + ([" " + art.YELLOW + self.t("relay_tier")] if count in (3, 6) else []))
            self.pause()
        elif key == "X":
            result = self.game.attack(self.pid)
            notes = [art.GREEN + self.t("hit", n=result["damage"])]
            if result["combo"]:
                notes.append(art.YELLOW + self.t("combo"))
            if result["loss"]:
                notes.append(art.RED + self.t("backfire", n=result["loss"]))
            if result["destroyed"]:
                notes.append(art.YELLOW + self.t("destroyed"))
            self.notice = "  ".join(notes[:2]) + ("\n " + "  ".join(notes[2:]) if notes[2:] else "")
