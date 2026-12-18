"""Funkstille: Regeln und Spielstand. Keine Ein-/Ausgabe.

Alle Änderungen laufen in einer SQLite-Transaktion (BEGIN IMMEDIATE): Spieler lesen, ändern, schreiben.
So überschreiben sich mehrere Nodes nie gegenseitig, und ein Verbindungsabbruch lässt keinen halben Stand zurück.
"""
import contextlib
import json
import random
import sqlite3
import time
import unicodedata

import texts

BASE_POWER = 20
MAX_RELAYS = 12
FINAL_RELAYS = 5
MAX_UPGRADE = 3
MAX_POSTS = 3
MESSAGE_LEN = 52
GHOST_RANGE = 50
FRAGMENTS = 12
UPGRADES = ("antenna", "decoder", "battery")

MORSE = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", (
    ".- -... -.-. -.. . ..-. --. .... .. .--- -.- .-.. -- -. --- .--. --.- .-. ... - ..- ...- .-- -..- -.-- --..").split()))


class GameError(Exception):
    """Aktion nicht möglich; der Text ist der Schlüssel in texts.py."""


def normalize(text):
    text = text.upper()
    for a, b in (("Ä", "AE"), ("Ö", "OE"), ("Ü", "UE"), ("ß", "SS"), ("ẞ", "SS")):
        text = text.replace(a, b)
    return "".join(c for c in text if "A" <= c <= "Z" or c.isdigit())


def clean(text, limit):
    """Fremdtext für die Anzeige: keine Steuerzeichen (ANSI-Einschleusung), keine überbreiten Zeichen."""
    out = "".join(c for c in str(text) if not unicodedata.category(c).startswith(("C", "M"))
                  and unicodedata.east_asian_width(c) not in ("W", "F"))
    return out.strip()[:limit]


def tier(player):
    return min(3, 1 + player["relays"] // 3)


def max_power(player):
    return BASE_POWER + 4 * player["battery"]


def relay_cost(player):
    return 60 + 20 * player["relays"]


def upgrade_cost(player, what):
    return 80 * (player[what] + 1)


def can_call_zero(player):
    return player["relays"] >= FINAL_RELAYS and player["fragments"] >= FRAGMENTS and not player["won"]


def make_puzzle(level, lang, rng):
    words, phrases = texts.WORDS[lang], texts.PHRASES[lang]
    kind = rng.choice({1: ("morse", "mirror"), 2: ("caesar", "numbers"), 3: ("caesar", "anagram")}[level])
    shift = 0
    if kind == "mirror":
        plain = rng.choice(phrases)
        cipher = plain[::-1]
    else:
        plain = rng.choice(words)
        if kind == "morse":
            cipher = " ".join(MORSE[c] for c in plain)
        elif kind == "numbers":
            cipher = "-".join(str(ord(c) - 64) for c in plain)
        elif kind == "caesar":
            shift = rng.randint(1, 9)
            cipher = "".join(chr((ord(c) - 65 + shift) % 26 + 65) for c in plain)
        else:
            letters = list(plain)
            while "".join(letters) == plain:
                rng.shuffle(letters)
            cipher = "".join(letters)
    return {"kind": kind, "plain": plain, "cipher": cipher, "shift": shift, "level": level, "tries": 3}


class Game:
    def __init__(self, path, rng=None, clock=time.time):
        self.rng = rng or random.Random()
        self.clock = clock
        self.db = sqlite3.connect(str(path), timeout=15, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        with self._tx():
            self.db.execute("""CREATE TABLE IF NOT EXISTS player (
                id TEXT PRIMARY KEY, name TEXT, day TEXT, power INTEGER DEFAULT 0, scrap INTEGER DEFAULT 30,
                reach INTEGER DEFAULT 0, relays INTEGER DEFAULT 0, antenna INTEGER DEFAULT 0,
                decoder INTEGER DEFAULT 0, battery INTEGER DEFAULT 0, fragments INTEGER DEFAULT 0,
                posts INTEGER DEFAULT 0, pending TEXT DEFAULT '', won TEXT DEFAULT '', x INTEGER DEFAULT 1,
                y INTEGER DEFAULT 6, explored TEXT DEFAULT '', task TEXT DEFAULT '', duels INTEGER DEFAULT 0,
                sent INTEGER DEFAULT 0, got INTEGER DEFAULT 0, got_day TEXT DEFAULT '')""")
            self.db.execute("""CREATE TABLE IF NOT EXISTS ether (
                id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL, name TEXT, text TEXT)""")

    def close(self):
        self.db.close()

    @contextlib.contextmanager
    def _tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        self.db.execute("COMMIT")

    def _today(self):
        return time.strftime("%Y-%m-%d", time.localtime(self.clock()))

    def _read(self, pid):
        row = self.db.execute("SELECT * FROM player WHERE id=?", (pid,)).fetchone()
        p = dict(row)
        for k in ("pending", "task"):
            p[k] = json.loads(p[k]) if p[k] else None
        return p

    def _write(self, p):
        data = dict(p, **{k: json.dumps(p[k]) if p[k] else "" for k in ("pending", "task")})
        cols = [k for k in data if k != "id"]
        self.db.execute("UPDATE player SET %s WHERE id=?" % ", ".join(k + "=?" for k in cols),
                        [data[k] for k in cols] + [p["id"]])

    def _refresh(self, p):
        """Neuer Kalendertag: Strom auffüllen, Funksprüche zurücksetzen, Relais liefern Schrott."""
        today = self._today()
        if p["day"] == today:
            return 0
        income = 5 * p["relays"] if p["day"] else 0
        p.update(day=today, power=max_power(p), posts=0, duels=0, sent=0, scrap=p["scrap"] + income)
        self._new_day(p)
        return income

    def _new_day(self, p):
        """Haken für die Erweiterungen (Tagesauftrag)."""

    def _progress(self, p, kind):
        """Haken: ein Schritt zum Tagesauftrag."""

    def _page_limit(self, p):
        return min(FRAGMENTS, 3 + p["relays"])

    @contextlib.contextmanager
    def _player(self, pid):
        with self._tx():
            p = self._read(pid)
            self._refresh(p)
            yield p
            self._write(p)

    def login(self, pid, name):
        """Spieler anlegen oder laden. Gibt (Spieler, neu, Schrott aus Relais) zurück."""
        with self._tx():
            new = self.db.execute("INSERT OR IGNORE INTO player (id, name, day) VALUES (?,?,'')",
                                  (pid, name)).rowcount == 1
            p = self._read(pid)
            p["name"] = clean(name, 16) or "?"
            income = self._refresh(p)
            self._write(p)
        return p, new, income

    def player(self, pid):
        with self._player(pid) as p:
            pass
        return p

    @staticmethod
    def _spend(p, power=0, scrap=0):
        if p["power"] < power:
            raise GameError("no_power")
        if p["scrap"] < scrap:
            raise GameError("no_scrap")
        p["power"] -= power
        p["scrap"] -= scrap

    def scan(self, pid):
        with self._player(pid) as p:
            if p["pending"]:
                raise GameError("pending")
            self._spend(p, power=2)
            roll = self.rng.random()
            signal_chance = 0.50 + 0.05 * p["antenna"]
            if roll < signal_chance:
                p["pending"] = make_puzzle(self.rng.randint(1, tier(p)), self._lang, self.rng)
                return "signal", None
            if roll < signal_chance + 0.20:
                p["pending"] = {"kind": "ghost", "target": self.rng.randint(1, GHOST_RANGE),
                                "tries": 5 + (p["antenna"] >= 2), "level": tier(p)}
                return "ghost", None
            if roll < 0.92:
                found = self.rng.randint(10, 25) + 8 * p["antenna"]
                p["scrap"] += found
                return "scrap", found
            return "silence", None

    _lang = "de"

    def set_lang(self, lang):
        self._lang = lang

    def answer(self, pid, text):
        """Lösungsversuch zum offenen Spruch: ("ok", Beute) / ("wrong", Rest) / ("lost", Klartext)."""
        with self._player(pid) as p:
            sig = p["pending"]
            if not sig or sig["kind"] == "ghost":
                raise GameError("no_signal")
            self._spend(p, power=1)
            if normalize(text) != normalize(sig["plain"]):
                sig["tries"] -= 1
                if sig["tries"] > 0:
                    return "wrong", sig["tries"]
                p["pending"] = None
                return "lost", sig["plain"]
            level = sig["level"]
            scrap = 15 + 10 * level + self.rng.randint(0, 15)
            reach = 5 * level
            p["scrap"] += scrap
            p["reach"] += reach
            p["pending"] = None
            self._progress(p, "decode")
            fragment = None
            if p["fragments"] < self._page_limit(p) and self.rng.random() < 0.6:
                fragment = p["fragments"]
                p["fragments"] += 1
            return "ok", (scrap, reach, fragment)

    def discard(self, pid):
        with self._player(pid) as p:
            if p["pending"] and p["pending"]["kind"] != "ghost":
                p["pending"] = None

    def tune(self, pid, guess):
        """Störgeist übertönen: ("ok", Beute) / ("higher"|"lower", Rest) / ("lost", Verlust, Ziel)."""
        with self._player(pid) as p:
            ghost = p["pending"]
            if not ghost or ghost["kind"] != "ghost":
                raise GameError("no_signal")
            if guess == ghost["target"]:
                scrap = 20 + 10 * ghost["level"]
                p["scrap"] += scrap
                p["reach"] += 8
                p["pending"] = None
                self._progress(p, "ghost")
                return "ok", scrap, None
            ghost["tries"] -= 1
            if ghost["tries"] > 0:
                return ("higher" if guess < ghost["target"] else "lower"), ghost["tries"], None
            loss = min(p["scrap"], 30)
            p["scrap"] -= loss
            p["pending"] = None
            return "lost", loss, ghost["target"]

    def upgrade(self, pid, what):
        assert what in UPGRADES
        with self._player(pid) as p:
            if p[what] >= MAX_UPGRADE:
                raise GameError("maxed")
            self._spend(p, scrap=upgrade_cost(p, what))
            p[what] += 1
            if what == "battery":
                p["power"] += 4

    def post(self, pid, text):
        text = clean(text, MESSAGE_LEN)
        if not text:
            return False
        with self._player(pid) as p:
            if p["posts"] >= MAX_POSTS:
                raise GameError("no_posts")
            self._spend(p, power=1)
            p["posts"] += 1
            self.db.execute("INSERT INTO ether (at, name, text) VALUES (?,?,?)", (self.clock(), p["name"], text))
            self.db.execute("DELETE FROM ether WHERE id <= (SELECT MAX(id) FROM ether) - 100")
        return True

    def messages(self, limit=12):
        rows = self.db.execute("SELECT at, name, text FROM ether ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in reversed(rows)]

    def call_zero(self, pid, word):
        with self._player(pid) as p:
            if not can_call_zero(p):
                raise GameError("not_ready")
            self._spend(p, power=5)
            if normalize(word) not in texts.FINAL_WORDS:
                return False
            p["won"] = self._today()
            p["reach"] += 200
            return True

    def ranking(self, limit=10):
        return [dict(r) for r in self.db.execute(
            "SELECT name, reach, relays, fragments, won FROM player ORDER BY reach DESC, name LIMIT ?", (limit,))]

    def network(self):
        """Relais aller Spieler zusammen."""
        return self.db.execute("SELECT COALESCE(SUM(relays), 0) FROM player").fetchone()[0]
