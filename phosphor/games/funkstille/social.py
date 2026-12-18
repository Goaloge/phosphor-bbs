"""Mitspieler: wer ist auf Sendung, Postfach, Pakete und Code-Duelle."""
import json

import engine
import world
from engine import GameError

ONLINE_SECONDS = 20
MAX_DUELS = 3
DUEL_DAYS = 3
SEND_PER_DAY = 100
NOTE_LEN = 30
FAILED = -1.0


class Social(world.World):
    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        with self._tx():
            self.db.execute("CREATE TABLE IF NOT EXISTS presence (pid TEXT PRIMARY KEY, at REAL)")
            self.db.execute("""CREATE TABLE IF NOT EXISTS inbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT, pid TEXT, at REAL, key TEXT, args TEXT, seen INTEGER DEFAULT 0)""")
            self.db.execute("""CREATE TABLE IF NOT EXISTS duel (
                id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL, a TEXT, b TEXT, kind TEXT, plain TEXT, cipher TEXT,
                a_start REAL, a_time REAL, a_tries INTEGER DEFAULT 3,
                b_start REAL, b_time REAL, b_tries INTEGER DEFAULT 3, done INTEGER DEFAULT 0)""")

    # ---- Anwesenheit ---------------------------------------------------------
    def heartbeat(self, pid):
        with self._tx():
            self.db.execute("INSERT OR REPLACE INTO presence (pid, at) VALUES (?,?)", (pid, self.clock()))

    def leave(self, pid):
        with self._tx():
            self.db.execute("DELETE FROM presence WHERE pid=?", (pid,))

    def online(self):
        rows = self.db.execute("SELECT p.id, p.name, p.x, p.y FROM presence s JOIN player p ON p.id = s.pid "
                               "WHERE s.at >= ? ORDER BY p.name", (self.clock() - ONLINE_SECONDS,))
        return [dict(r) for r in rows]

    def others(self, pid, limit=9):
        """Mitspieler, die Anwesenden zuerst."""
        live = {o["id"] for o in self.online()}
        rows = [dict(r, online=r["id"] in live) for r in
                self.db.execute("SELECT id, name, reach FROM player WHERE id != ? ORDER BY reach DESC, name", (pid,))]
        return sorted(rows, key=lambda r: not r["online"])[:limit]

    def _name(self, pid):
        row = self.db.execute("SELECT name FROM player WHERE id=?", (pid,)).fetchone()
        return row["name"] if row else "?"

    # ---- Postfach und Pakete -------------------------------------------------
    def _mail(self, pid, key, **args):
        self.db.execute("INSERT INTO inbox (pid, at, key, args) VALUES (?,?,?,?)",
                        (pid, self.clock(), key, json.dumps(args)))

    def unread(self, pid):
        return self.db.execute("SELECT COUNT(*) FROM inbox WHERE pid=? AND seen=0", (pid,)).fetchone()[0]

    def read_mail(self, pid, limit=12):
        with self._tx():
            rows = self.db.execute("SELECT * FROM inbox WHERE pid=? ORDER BY id DESC LIMIT ?", (pid, limit)).fetchall()
            self.db.execute("UPDATE inbox SET seen=1 WHERE pid=?", (pid,))
            self.db.execute("DELETE FROM inbox WHERE pid=? AND id NOT IN "
                            "(SELECT id FROM inbox WHERE pid=? ORDER BY id DESC LIMIT 30)", (pid, pid))
        return [dict(r, args=json.loads(r["args"])) for r in rows]

    def send_package(self, pid, to, amount, note=""):
        """Schrott verschenken. Je Tag höchstens SEND_PER_DAY senden und empfangen."""
        with self._player(pid) as p:
            row = self.db.execute("SELECT got, got_day FROM player WHERE id=?", (to,)).fetchone()
            if not row or to == pid:
                raise GameError("no_player")
            got = row["got"] if row["got_day"] == self._today() else 0
            if amount < 1:
                raise GameError("bad_amount")
            if p["sent"] + amount > SEND_PER_DAY or got + amount > SEND_PER_DAY:
                raise GameError("send_limit")
            self._spend(p, power=1, scrap=amount)
            p["sent"] += amount
            self.db.execute("UPDATE player SET scrap=scrap+?, got=?, got_day=? WHERE id=?",
                            (amount, got + amount, self._today(), to))
            self._mail(to, "mail_package", who=p["name"], n=amount, note=engine.clean(note, NOTE_LEN))

    # ---- Duelle --------------------------------------------------------------
    def _duel_code(self):
        """Sprachneutral: zufällige Buchstaben, damit Deutsch und Englisch gleiche Chancen haben."""
        plain = "".join(self.rng.choice("ABCDEFGHIKLMNOPRSTUW") for _ in range(5))
        kind = self.rng.choice(("morse", "numbers"))
        cipher = (" ".join(engine.MORSE[c] for c in plain) if kind == "morse"
                  else "-".join(str(ord(c) - 64) for c in plain))
        return kind, plain, cipher

    def challenge(self, pid, to):
        with self._tx():
            self._expire()
        with self._player(pid) as p:
            if to == pid or not self.db.execute("SELECT 1 FROM player WHERE id=?", (to,)).fetchone():
                raise GameError("no_player")
            if self.db.execute("SELECT 1 FROM duel WHERE done=0 AND ((a=? AND b=?) OR (a=? AND b=?))",
                               (pid, to, to, pid)).fetchone():
                raise GameError("duel_open")
            if p["duels"] >= MAX_DUELS:
                raise GameError("duel_limit")
            p["duels"] += 1
            kind, plain, cipher = self._duel_code()
            duel = self.db.execute("INSERT INTO duel (at, a, b, kind, plain, cipher) VALUES (?,?,?,?,?,?)",
                                   (self.clock(), pid, to, kind, plain, cipher)).lastrowid
            self._mail(to, "mail_duel", who=p["name"])
            return duel

    def open_duels(self, pid):
        with self._tx():
            self._expire()
        out = []
        for row in self.db.execute("SELECT * FROM duel WHERE done=0 AND (a=? OR b=?) ORDER BY id", (pid, pid)):
            me, you = ("a", "b") if row["a"] == pid else ("b", "a")
            out.append({"id": row["id"], "other": row[you], "name": self._name(row[you]),
                        "mine": row[me + "_time"], "theirs": row[you + "_time"],
                        "their_start": row[you + "_start"]})
        return out

    def _side(self, pid, duel):
        row = self.db.execute("SELECT * FROM duel WHERE id=?", (duel,)).fetchone()
        if not row or row["done"] or pid not in (row["a"], row["b"]):
            raise GameError("duel_gone")
        side = "a" if row["a"] == pid else "b"
        if row[side + "_time"] is not None:
            raise GameError("duel_played")
        return row, side

    def start_duel(self, pid, duel):
        """Code zeigen; ab dem ersten Ansehen läuft die eigene Uhr, auch wenn man auflegt."""
        with self._tx():
            row, side = self._side(pid, duel)
            if row[side + "_start"] is None:
                self.db.execute("UPDATE duel SET %s_start=? WHERE id=?" % side, (self.clock(), duel))
        return {"kind": row["kind"], "cipher": row["cipher"], "tries": row[side + "_tries"]}

    def answer_duel(self, pid, duel, text):
        """("ok", Sekunden) / ("wrong", Rest) / ("lost", Klartext)"""
        with self._tx():
            row, side = self._side(pid, duel)
            if row[side + "_start"] is None:
                raise GameError("duel_gone")
            if engine.normalize(text) == row["plain"]:
                seconds = round(max(0.1, self.clock() - row[side + "_start"]), 1)
                self.db.execute("UPDATE duel SET %s_time=? WHERE id=?" % side, (seconds, duel))
                result = "ok", seconds
            else:
                tries = row[side + "_tries"] - 1
                self.db.execute("UPDATE duel SET %s_tries=? WHERE id=?" % side, (tries, duel))
                if tries > 0:
                    return "wrong", tries
                self.db.execute("UPDATE duel SET %s_time=? WHERE id=?" % side, (FAILED, duel))
                result = "lost", row["plain"]
            self._settle(duel)
        return result

    def _settle(self, duel, force=False):
        row = self.db.execute("SELECT * FROM duel WHERE id=?", (duel,)).fetchone()
        times = {row["a"]: row["a_time"], row["b"]: row["b_time"]}
        if row["done"] or (not force and None in times.values()):
            return
        self.db.execute("UPDATE duel SET done=1 WHERE id=?", (duel,))
        solved = {k: v for k, v in times.items() if v is not None and v != FAILED}
        winner = min(solved, key=solved.get) if solved else None
        if len(solved) == 2 and len(set(solved.values())) == 1:
            winner = None
        for pid, other in ((row["a"], row["b"]), (row["b"], row["a"])):
            if winner is None:
                self._mail(pid, "mail_draw", who=self._name(other))
                continue
            won = pid == winner
            self.db.execute("UPDATE player SET scrap=scrap+?, reach=reach+? WHERE id=?",
                            (25 if won else 0, 10 if won else 2, pid))
            self._mail(pid, "mail_won" if won else "mail_lost", who=self._name(other))

    def _expire(self):
        for row in self.db.execute("SELECT id FROM duel WHERE done=0 AND at < ?",
                                   (self.clock() - DUEL_DAYS * 86400,)).fetchall():
            self._settle(row["id"], force=True)
