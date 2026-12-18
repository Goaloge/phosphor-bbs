"""Die gemeinsame Welt: Karte, Erkundung, Relaisnetz, Störsender und Tagesaufträge."""
import json
import random

import engine
from engine import GameError

WIDTH, HEIGHT = 16, 8
HQ = (1, 6)
ZERO = (14, 1)
RANGE = 2                       # so weit reicht ein Relais
COMBO_SECONDS = 600
TASKS = {"explore": 6, "decode": 2, "ghost": 1, "jammer": 3}
TASK_REWARD = 60


def _make_terrain():
    """Feste Landschaft, für alle gleich. p Ebene, f Wald, w Wasser, r Ruinen, c Stadt, m Berg"""
    rng = random.Random(1977)
    grid = [[rng.choice("pppppfffrrcm") for _x in range(WIDTH)] for _y in range(HEIGHT)]
    x = 7
    for y in range(HEIGHT):                                # ein Fluss von Nord nach Süd
        grid[y][x] = "w"
        if y not in (2, 5):                                # zwei schmale Stellen
            grid[y][x + 1] = "w"
        x = max(6, min(9, x + rng.choice((-1, 0, 1))))
    grid[HQ[1]][HQ[0]] = "p"
    grid[ZERO[1]][ZERO[0]] = "m"
    return ["".join(row) for row in grid]


TERRAIN = _make_terrain()


def distance(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def index(x, y):
    return y * WIDTH + x


class World(engine.Game):
    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        with self._tx():
            self.db.execute("CREATE TABLE IF NOT EXISTS relay (x INTEGER, y INTEGER, pid TEXT, PRIMARY KEY (x, y))")
            self.db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
            if not self.db.execute("SELECT 1 FROM meta WHERE key='jammer'").fetchone():
                self._save_jammer(self._new_jammer(1))

    # ---- Tagesauftrag --------------------------------------------------------
    def _new_day(self, p):
        p["task"] = {"kind": self.rng.choice(sorted(TASKS)), "done": 0}

    def _progress(self, p, kind):
        task = p["task"]
        if task and task["kind"] == kind and task["done"] < TASKS[kind]:
            task["done"] += 1
            if task["done"] == TASKS[kind]:
                p["scrap"] += TASK_REWARD
                p["reach"] += 10
                self._mail(p["id"], "mail_task", n=TASK_REWARD)

    def _mail(self, pid, key, **args):
        """Haken: Nachricht ins Postfach (siehe social.py)."""

    # ---- Netz ----------------------------------------------------------------
    def relays(self):
        return {(r["x"], r["y"]): r["pid"] for r in self.db.execute("SELECT x, y, pid FROM relay")}

    def network(self):
        return self.db.execute("SELECT COUNT(*) FROM relay").fetchone()[0]

    def linked(self):
        """Reicht das gemeinsame Netz bis NULLPUNKT?"""
        return any(distance(pos, ZERO) <= RANGE for pos in self.relays())

    def _page_limit(self, p):
        return min(engine.FRAGMENTS, 3 + p["relays"] + self.network() // 2)

    def build_problem(self, p, relays=None, jammer=None):
        """Warum hier kein Relais stehen kann ("" = geht)."""
        relays = self.relays() if relays is None else relays
        jammer = jammer or self.jammer()
        pos = (p["x"], p["y"])
        if p["relays"] >= engine.MAX_RELAYS:
            return "relays_full"
        if pos in relays or pos in (HQ, ZERO):
            return "occupied"
        if TERRAIN[pos[1]][pos[0]] == "w":
            return "on_water"
        if distance(pos, (jammer["x"], jammer["y"])) <= 1:
            return "jammed"
        if not any(distance(pos, other) <= RANGE for other in list(relays) + [HQ]):
            return "too_far"
        return ""

    def build_relay(self, pid):
        with self._player(pid) as p:
            problem = self.build_problem(p)
            if problem:
                raise GameError(problem)
            self._spend(p, power=3, scrap=engine.relay_cost(p))
            self.db.execute("INSERT INTO relay (x, y, pid) VALUES (?,?,?)", (p["x"], p["y"], pid))
            p["relays"] += 1
            p["reach"] += 20
            return p["relays"]

    def can_call(self, p):
        return engine.can_call_zero(p) and self.linked()

    def call_zero(self, pid, word):
        if not self.linked():
            raise GameError("not_ready")
        return super().call_zero(pid, word)

    # ---- Erkundung -----------------------------------------------------------
    def explored(self, p):
        seen = p["explored"] or "0" * (WIDTH * HEIGHT)
        return {(i % WIDTH, i // WIDTH) for i, c in enumerate(seen) if c == "1"}

    @staticmethod
    def _reveal(p, x, y):
        seen = list(p["explored"] or "0" * (WIDTH * HEIGHT))
        fresh = seen[index(x, y)] != "1"
        seen[index(x, y)] = "1"
        p["explored"] = "".join(seen)
        return fresh

    def move(self, pid, dx, dy):
        """Ein Feld weiter. Gibt (Ereignis, Wert) zurück."""
        with self._player(pid) as p:
            x, y = p["x"] + dx, p["y"] + dy
            if not (0 <= x < WIDTH and 0 <= y < HEIGHT):
                raise GameError("edge")
            if p["pending"] and p["pending"]["kind"] == "ghost":
                raise GameError("ghost_first")
            terrain = TERRAIN[y][x]
            self._spend(p, power=2 if terrain == "w" else 1)
            p["x"], p["y"] = x, y
            self._reveal(p, *HQ)
            if not self._reveal(p, x, y) or (x, y) == HQ:
                return "moved", None
            self._progress(p, "explore")
            p["reach"] += 1
            return self._discover(p, terrain)

    def _discover(self, p, terrain):
        roll = self.rng.random()
        loot = {"r": 0.45, "c": 0.45, "m": 0.25, "f": 0.25, "p": 0.15, "w": 0.10}[terrain]
        ghost = {"r": 0.15, "c": 0.20, "m": 0.15, "f": 0.15, "p": 0.08, "w": 0.15}[terrain]
        if roll < loot:
            found = self.rng.randint(12, 30) + 6 * p["antenna"]
            p["scrap"] += found
            return "scrap", found
        if roll < loot + ghost:
            p["pending"] = {"kind": "ghost", "target": self.rng.randint(1, engine.GHOST_RANGE),
                            "tries": 5 + (p["antenna"] >= 2), "level": engine.tier(p)}
            return "ghost", None
        if not p["pending"] and roll < loot + ghost + (0.35 if terrain == "m" else 0.15):
            p["pending"] = engine.make_puzzle(self.rng.randint(1, engine.tier(p)), self._lang, self.rng)
            return "signal", None
        return "nothing", None

    def go_home(self, pid):
        with self._player(pid) as p:
            p["x"], p["y"] = HQ

    # ---- Störsender ----------------------------------------------------------
    def _new_jammer(self, level):
        taken = set(self.relays()) | {HQ, ZERO}
        spots = [(x, y) for y in range(HEIGHT) for x in range(WIDTH)
                 if TERRAIN[y][x] != "w" and (x, y) not in taken and distance((x, y), HQ) >= 4
                 and distance((x, y), ZERO) >= 2]
        x, y = self.rng.choice(spots or [(12, 5)])
        hp = 120 + 80 * level
        return {"x": x, "y": y, "hp": hp, "max": hp, "level": level, "hits": {}, "last": {}}

    def _save_jammer(self, jammer):
        self.db.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('jammer', ?)", (json.dumps(jammer),))

    def jammer(self):
        return json.loads(self.db.execute("SELECT value FROM meta WHERE key='jammer'").fetchone()[0])

    def attack(self, pid):
        """Den Störsender beschießen. Gibt ein dict mit damage, combo, loss, destroyed zurück."""
        with self._player(pid) as p:
            jammer = self.jammer()
            if distance((p["x"], p["y"]), (jammer["x"], jammer["y"])) > RANGE:
                raise GameError("jammer_far")
            self._spend(p, power=2)
            now = self.clock()
            damage = self.rng.randint(10, 20) + 5 * p["antenna"] + p["relays"]
            combo = any(other != pid and now - at <= COMBO_SECONDS for other, at in jammer["last"].items())
            if combo:
                damage += damage // 2
            damage = min(damage, jammer["hp"])
            jammer["hp"] -= damage
            jammer["hits"][pid] = jammer["hits"].get(pid, 0) + damage
            jammer["last"][pid] = now
            self._progress(p, "jammer")
            result = {"damage": damage, "combo": combo, "loss": 0, "destroyed": False}
            if jammer["hp"] > 0:
                if self.rng.random() < 0.2:
                    result["loss"] = min(p["scrap"], 10)
                    p["scrap"] -= result["loss"]
                self._save_jammer(jammer)
            else:
                result["destroyed"] = True
                self._pay_out(p, jammer)
                self._save_jammer(self._new_jammer(jammer["level"] + 1))
            return result

    def _pay_out(self, attacker, jammer):
        """Belohnung nach Anteil am Schaden, auch für alle, die gerade nicht da sind."""
        total = sum(jammer["hits"].values())
        for pid, dealt in jammer["hits"].items():
            share = dealt / total
            scrap = 20 + int(100 * jammer["level"] * share)
            reach = 10 + int(40 * share)
            if pid == attacker["id"]:
                attacker["scrap"] += scrap
                attacker["reach"] += reach
            else:
                self.db.execute("UPDATE player SET scrap=scrap+?, reach=reach+? WHERE id=?", (scrap, reach, pid))
            self._mail(pid, "mail_jammer", level=jammer["level"], scrap=scrap, reach=reach)
