"""Saison: Winter mit Frost, Ende (Netz gerettet / Große Abschaltung), Tauwetter, Neustart, Ewige Liste."""
import datetime
import json

import balance
import engine
import social
from engine import GameError


def _date(text):
    return datetime.date.fromisoformat(text)


class Season(social.Social):
    def __init__(self, *args, **kw):
        social.Social.__init__(self, *args, **kw)
        with self._tx():
            self.db.execute("CREATE TABLE IF NOT EXISTS season (id INTEGER PRIMARY KEY CHECK (id=1), no INTEGER,"
                            " start TEXT, end TEXT, goal INTEGER, pages INTEGER DEFAULT 0, state TEXT,"
                            " result TEXT DEFAULT '', reset_day TEXT DEFAULT '')")
            self.db.execute("CREATE TABLE IF NOT EXISTS hall (season INTEGER PRIMARY KEY, result TEXT, data TEXT)")
            if self.db.execute("SELECT 1 FROM season").fetchone() is None:
                self._open_season(1)

    # --- Zustand -------------------------------------------------------------------------------
    def _open_season(self, no, days=balance.SEASON_DAYS):
        start = _date(self._today())
        end = start + datetime.timedelta(days=days)
        self.db.execute("INSERT OR REPLACE INTO season (id, no, start, end, goal, pages, state, result, reset_day)"
                        " VALUES (1, ?, ?, ?, ?, 0, 'run', '', '')",
                        (no, start.isoformat(), end.isoformat(), balance.SEASON_GOAL))

    def season_info(self):
        row = dict(self.db.execute("SELECT * FROM season WHERE id=1").fetchone())
        today = _date(self._today())
        row["day"] = (today - _date(row["start"])).days + 1
        row["days"] = (_date(row["end"]) - _date(row["start"])).days
        row["frost"] = row["state"] == "run" and row["day"] >= balance.FROST_DAY
        if row["state"] == "ended" and row["reset_day"]:
            row["thaw_left"] = max(0, (_date(row["reset_day"]) - today).days)
        return row

    def bill_factor(self):
        return balance.FROST_BILL if self.season_info()["frost"] else 1.0

    def _on_pages(self, p, n):
        p["pages"] += n
        self.db.execute("UPDATE season SET pages=pages+? WHERE id=1", (n,))

    def check_season(self):
        """Prüft Ende und Neustart. Wird bei Anmeldung und Spielhandlungen aufgerufen."""
        with self._tx():
            s = self.season_info()
            if s["state"] == "run":
                if s["pages"] >= s["goal"]:
                    self._end("saved")
                elif self._today() >= s["end"]:
                    self._end("shutdown")
            elif s["state"] == "ended" and s["reset_day"] and self._today() >= s["reset_day"]:
                self._restart(s["no"])

    def _end(self, result):
        s = self.season_info()

        def first(sql):
            row = self.db.execute(sql).fetchone()
            return row[0] if row else ""

        data = {"rep": first("SELECT name FROM player ORDER BY rep DESC, earned DESC LIMIT 1"),
                "earned": first("SELECT name FROM player ORDER BY earned DESC LIMIT 1"),
                "pages": first("SELECT name FROM player WHERE pages>0 ORDER BY pages DESC LIMIT 1"),
                "team": first("SELECT t.name FROM teams t JOIN player p ON p.team=t.id GROUP BY t.id"
                              " ORDER BY SUM(p.rep) DESC LIMIT 1"),
                "total": s["pages"], "goal": s["goal"]}
        self.db.execute("INSERT OR REPLACE INTO hall VALUES (?,?,?)", (s["no"], result, json.dumps(data)))
        reset = _date(self._today()) + datetime.timedelta(days=balance.THAW_DAYS)
        self.db.execute("UPDATE season SET state='ended', result=?, reset_day=? WHERE id=1",
                        (result, reset.isoformat()))

    def _restart(self, old_no):
        """Weicher Neustart: Credits und Teile weg, ein Erbstück bleibt, Ruf auf ein Zehntel (höchstens 50)."""
        for row in self.db.execute("SELECT id FROM player").fetchall():
            p = self._read(row["id"])
            best = max(p["comps"], key=lambda k: p["comps"][k]["lv"])
            heirloom = min(balance.SEASON_KEEP_LEVEL, p["comps"][best]["lv"])
            p["comps"] = engine.new_comps()
            p["comps"][best]["lv"] = max(1, heirloom)
            tool = max(p["tools"], key=lambda k: p["tools"][k]) if p["tools"] else None
            p["tools"] = {"pass": 1, "logs": 1}
            if tool:
                p["tools"][tool] = max(p["tools"].get(tool, 0), min(balance.SEASON_KEEP_LEVEL, 3))
            p.update(credits=balance.START_CREDITS, rep=min(50, p["rep"] // 10), suspicion=0, open_logs=0,
                     data=[], active=[], knowledge={}, campaign={}, pages=0, earned=0, done=0, busted=0,
                     defense={"pass": 1}, relay=0, day="", report=[], actions=balance.DAILY_ACTIONS)
            self._write(p)
        self.db.execute("DELETE FROM market")
        self.db.execute("UPDATE teams SET cash=0")
        self._open_season(old_no + 1)

    def force_end(self, result="shutdown"):
        with self._tx():
            if self.season_info()["state"] == "run":
                self._end(result)

    def force_restart(self):
        with self._tx():
            s = self.season_info()
            if s["state"] == "ended":
                self._restart(s["no"])

    def set_days(self, days):
        with self._tx():
            s = self.season_info()
            end = _date(s["start"]) + datetime.timedelta(days=int(days))
            self.db.execute("UPDATE season SET end=? WHERE id=1", (end.isoformat(),))

    def hall(self):
        rows = self.db.execute("SELECT season, result, data FROM hall ORDER BY season DESC LIMIT 6").fetchall()
        return [{"season": r["season"], "result": r["result"], **json.loads(r["data"])} for r in rows]

    # --- Spiel ---------------------------------------------------------------------------------
    def login(self, pid, name):
        self.check_season()
        p = engine.Game.login(self, pid, name)
        return p

    def _frozen(self):
        self.check_season()
        if self.season_info()["state"] == "ended":
            raise GameError("thaw")

    def begin_hack(self, pid, skey, chain):
        self._frozen()
        p, s, contract, extras = social.Social.begin_hack(self, pid, skey, chain)
        if self.season_info()["frost"]:
            extras["factor"] *= balance.FROST_TRACE
        return p, s, contract, extras

    def begin_attack(self, pid, target_name, chain):
        self._frozen()
        return social.Social.begin_attack(self, pid, target_name, chain)

    def needs_epilog(self, pid):
        s = self.season_info()
        p = self._read(pid)
        return s if s["state"] == "ended" and p["seen_season"] < s["no"] else None

    def mark_epilog(self, pid):
        with self._tx():
            p = self._read(pid)
            p["seen_season"] = self.season_info()["no"]
            self._write(p)
