"""Mehrspieler-Teil von Spurlos: Post, Angriffe, Relais, Teams, Spielermarkt, Funk."""
import datetime
import json
import time

import balance
import world
import engine
from engine import GameError, clean


class Social(engine.Game):
    def __init__(self, path, rng=None, clock=time.time):
        engine.Game.__init__(self, path, rng, clock)
        self._relays = {}
        with self._tx():
            for ddl in (
                "CREATE TABLE IF NOT EXISTS mail (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL, to_id TEXT,"
                " from_name TEXT, text TEXT, read INTEGER DEFAULT 0)",
                "CREATE TABLE IF NOT EXISTS chat (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL, name TEXT,"
                " text TEXT, who TEXT)",
                "CREATE TABLE IF NOT EXISTS attacks (day TEXT, attacker TEXT, target TEXT)",
                "CREATE TABLE IF NOT EXISTS teams (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE,"
                " founder TEXT, cash INTEGER DEFAULT 0)",
                "CREATE TABLE IF NOT EXISTS invites (team INTEGER, pid TEXT, PRIMARY KEY (team, pid))",
                "CREATE TABLE IF NOT EXISTS market (id INTEGER PRIMARY KEY AUTOINCREMENT, seller TEXT,"
                " seller_name TEXT, item TEXT, price INTEGER, exp TEXT)"):
                self.db.execute(ddl)

    # --- Post ----------------------------------------------------------------------------------
    def _find(self, name):
        row = self.db.execute("SELECT id, name FROM player WHERE lower(name)=lower(?)", (clean(name),)).fetchone()
        return row

    def send_mail(self, pid, to_name, text):
        text = clean(text, balance.MAIL_LEN)
        if not text:
            raise GameError("empty")
        with self._tx():
            me = self._read(pid)
            target = self._find(to_name)
            if target is None:
                raise GameError("notarget")
            if target["id"] == pid:
                raise GameError("self")
            recent = self.db.execute("SELECT COUNT(*) FROM mail WHERE from_name=? AND at>?",
                                     (me["name"], self.clock() - 3600)).fetchone()[0]
            if recent >= balance.MAIL_PER_HOUR:
                raise GameError("rate")
            self.db.execute("INSERT INTO mail (at, to_id, from_name, text) VALUES (?,?,?,?)",
                            (self.clock(), target["id"], me["name"], text))

    def inbox(self, pid, limit=12):
        rows = self.db.execute("SELECT id, at, from_name, text, read FROM mail WHERE to_id=? ORDER BY id DESC LIMIT ?",
                               (pid, limit)).fetchall()
        return [dict(r) for r in rows]

    def unread(self, pid):
        return self.db.execute("SELECT COUNT(*) FROM mail WHERE to_id=? AND read=0", (pid,)).fetchone()[0]

    def mark_read(self, pid, mail_id):
        with self._tx():
            self.db.execute("UPDATE mail SET read=1 WHERE id=? AND to_id=?", (mail_id, pid))

    def delete_mail(self, pid, mail_id):
        with self._tx():
            self.db.execute("DELETE FROM mail WHERE id=? AND to_id=?", (mail_id, pid))

    # --- Funk (Chat) ---------------------------------------------------------------------------
    def say(self, pid, text):
        text = clean(text, 70)
        if not text:
            raise GameError("empty")
        with self._tx():
            me = self._read(pid)
            n = self.db.execute("SELECT COUNT(*) FROM chat WHERE who=? AND at>?", (pid, self.clock() - 60)).fetchone()[0]
            if n >= balance.CHAT_PER_MIN:
                raise GameError("rate")
            self.db.execute("INSERT INTO chat (at, name, text, who) VALUES (?,?,?,?)",
                            (self.clock(), me["name"], text, pid))
            self.db.execute("DELETE FROM chat WHERE id <= (SELECT MAX(id) FROM chat) - 60")

    def chat_lines(self, limit=14):
        rows = self.db.execute("SELECT id, name, text FROM chat ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in reversed(rows)]

    # --- Abwehr und Relais ---------------------------------------------------------------------
    def set_defense(self, pid, defense):
        with self._tx():
            p = self._read(pid)
            top = balance.defense_max_level(p["comps"]["shield"]["lv"])
            clean_def = {}
            for k, v in defense.items():
                if k not in balance.SECURITIES:
                    raise GameError("unknown")
                v = int(v)
                if v > top:
                    raise GameError("toohigh")
                if v > 0:
                    clean_def[k] = v
            if "pass" not in clean_def:
                clean_def["pass"] = 1
            if sum(clean_def.values()) > balance.defense_budget(p["comps"]["shield"]["lv"]):
                raise GameError("budget")
            p["defense"] = clean_def
            self._write(p)
            return clean_def

    def set_relay(self, pid, on):
        with self._tx():
            p = self._read(pid)
            p["relay"] = 1 if on else 0
            self._write(p)

    def _days_old(self, p):
        try:
            made = datetime.date.fromisoformat(p["created"])
            today = datetime.date.fromisoformat(self._today())
            return (today - made).days
        except ValueError:
            return 99

    def protected(self, target):
        return self._days_old(target) < balance.NEWBIE_DAYS and target["rep"] < balance.NEWBIE_REP

    def targets(self, pid, limit=12):
        """Mögliche Ziele: andere Spieler, nach Ruf sortiert."""
        me = self._read(pid)
        rows = self.db.execute("SELECT id FROM player WHERE id<>? ORDER BY rep DESC, name LIMIT ?",
                               (pid, limit)).fetchall()
        out = []
        for r in rows:
            t = self._read(r["id"])
            out.append({"id": t["id"], "name": t["name"], "rep": t["rep"], "protected": self.protected(t),
                        "mine": me["team"] and me["team"] == t["team"]})
        return out

    # --- Einbruch mit Relais-Spielern ----------------------------------------------------------
    def begin_hack(self, pid, skey, chain):
        p, s, contract, extras = engine.Game.begin_hack(self, pid, skey, chain)
        self._relays[pid] = self._pay_relays(pid, len(chain))
        extras["relays"] = [name for _, name in self._relays[pid]]
        return p, s, contract, extras

    def _pay_relays(self, pid, count):
        owners = []
        if count < 1:
            return owners
        with self._tx():
            rows = self.db.execute("SELECT id, name FROM player WHERE relay=1 AND id<>?", (pid,)).fetchall()
            rows = list(rows)
            self.rng.shuffle(rows)
            for r in rows[:count]:
                self.db.execute("UPDATE player SET credits=credits+? WHERE id=?", (balance.RELAY_PAY, r["id"]))
                owners.append((r["id"], r["name"]))
        return owners

    def _tell(self, pid, entry):
        p = self._read(pid)
        p["report"].append(entry)
        p["report"] = p["report"][-20:]
        self._write(p)

    def end_hack(self, pid, skey, result, chain_len):
        out = engine.Game.end_hack(self, pid, skey, result, chain_len)
        owners = self._relays.pop(pid, [])
        if owners:
            with self._tx():
                me = self._read(pid)
                for oid, _ in owners:
                    self._tell(oid, ["relay", skey, me["name"] if result["open_logs"] > 0 else ""])
        return out

    # --- Angriff auf einen Rechner -------------------------------------------------------------
    def attack_server(self, target):
        """Virtueller Server aus der Abwehr des Ziels: (Server, Sicherungen)."""
        sec = dict(target["defense"]) or {"pass": 1}
        diff = max(sec.values())
        return {"key": "@" + target["name"], "region": "-", "ridx": 0, "need": 0, "diff": diff}, sec

    def begin_attack(self, pid, target_name, chain):
        with self._tx():
            p = self._read(pid)
            row = self._find(target_name)
            if row is None:
                raise GameError("notarget")
            if row["id"] == pid:
                raise GameError("self")
            t = self._read(row["id"])
            if self.protected(t):
                raise GameError("protected")
            if p["team"] and p["team"] == t["team"]:
                raise GameError("teammate")
            day = self._today()
            if self.db.execute("SELECT COUNT(*) FROM attacks WHERE day=? AND target=?", (day, t["id"])).fetchone()[0] \
                    >= balance.ATTACKS_PER_TARGET:
                raise GameError("limit_target")
            if self.db.execute("SELECT COUNT(*) FROM attacks WHERE day=? AND attacker=?", (day, pid)).fetchone()[0] \
                    >= balance.ATTACKS_PER_DAY:
                raise GameError("limit_self")
            net = p["comps"]["net"]["lv"]
            if len(chain) > world.max_hops(net):
                raise GameError("chain")
            self._spend(p, balance.HOP_FEE * len(chain), balance.SCENE_COST)
            for k in ("cpu", "ram", "net"):
                p["comps"][k]["cond"] = max(0, p["comps"][k]["cond"] - 2)
            self._write(p)
            self.db.execute("INSERT INTO attacks VALUES (?,?,?)", (day, pid, t["id"]))
            server, sec = self.attack_server(t)
        self._relays[pid] = self._pay_relays(pid, len(chain))
        return p, server, sec, t["id"], {"factor": 1.0, "login": False,
                                         "relays": [n for _, n in self._relays[pid]]}

    def end_attack(self, pid, tid, result, chain_len):
        out = {"credits": 0, "rep": 0, "fine": 0, "open_logs": result["open_logs"], "busted": result["busted"],
               "contract": None}
        with self._tx():
            p = self._read(pid)
            t = self._read(tid)
            _, sec = self.attack_server(t)
            diff = max(sec.values())
            if result["busted"]:
                fine = min(p["credits"], max(balance.FINE_MIN, int(p["credits"] * balance.FINE_SHARE)))
                loss = min(p["rep"], diff * 2)
                p["credits"] -= fine
                p["rep"] -= loss
                p["suspicion"] += 25
                p["busted"] += 1
                t["credits"] += fine // 2
                out.update(fine=fine, rep=-loss)
                t["report"].append(["caught", p["name"], fine // 2])
            else:
                p["open_logs"] += result["open_logs"]
                if result["acted"]:
                    loot = min(int(t["credits"] * balance.ATTACK_SHARE), balance.ATTACK_CAP_PER_LEVEL * diff)
                    t["credits"] -= loot
                    p["credits"] += loot
                    p["earned"] += loot
                    gain = 0 if t["rep"] * 2 < p["rep"] else min(8, 1 + diff * 2)
                    p["rep"] += gain
                    p["suspicion"] += 3 + diff * 2 + result["open_logs"] * 2
                    out.update(credits=loot, rep=gain)
                    t["report"].append(["attacked", loot, p["name"] if result["open_logs"] > 0 else ""])
            t["report"] = t["report"][-20:]
            p["suspicion"] = min(100, p["suspicion"])
            self._write(p)
            self._write(t)
            out["suspicion"] = p["suspicion"]
            owners = self._relays.pop(pid, [])
            for oid, _ in owners:
                self._tell(oid, ["relay", "@" + t["name"], p["name"] if result["open_logs"] > 0 else ""])
        return out

    # --- Teams ---------------------------------------------------------------------------------
    def team_of(self, pid):
        p = self._read(pid)
        if not p["team"]:
            return None
        row = self.db.execute("SELECT * FROM teams WHERE id=?", (p["team"],)).fetchone()
        if row is None:
            return None
        members = self.db.execute("SELECT id, name, rep FROM player WHERE team=? ORDER BY rep DESC",
                                  (row["id"],)).fetchall()
        return {"id": row["id"], "name": row["name"], "founder": row["founder"], "cash": row["cash"],
                "members": [dict(m) for m in members]}

    def create_team(self, pid, name):
        name = clean(name, 16)
        if len(name) < 3:
            raise GameError("shortname")
        with self._tx():
            p = self._read(pid)
            if p["team"]:
                raise GameError("inteam")
            self._spend(p, balance.TEAM_COST)
            try:
                cur = self.db.execute("INSERT INTO teams (name, founder) VALUES (?,?)", (name, pid))
            except Exception:
                raise GameError("nameused")
            p["team"] = cur.lastrowid
            self._write(p)

    def invite(self, pid, target_name):
        with self._tx():
            p = self._read(pid)
            team = self.db.execute("SELECT * FROM teams WHERE id=?", (p["team"],)).fetchone() if p["team"] else None
            if team is None or team["founder"] != pid:
                raise GameError("notfounder")
            row = self._find(target_name)
            if row is None:
                raise GameError("notarget")
            if self.db.execute("SELECT COUNT(*) FROM player WHERE team=?", (team["id"],)).fetchone()[0] >= balance.TEAM_MAX:
                raise GameError("teamfull")
            self.db.execute("INSERT OR IGNORE INTO invites VALUES (?,?)", (team["id"], row["id"]))

    def invites_for(self, pid):
        rows = self.db.execute("SELECT t.id, t.name FROM invites i JOIN teams t ON t.id=i.team WHERE i.pid=?",
                               (pid,)).fetchall()
        return [dict(r) for r in rows]

    def join(self, pid, team_id):
        with self._tx():
            p = self._read(pid)
            if p["team"]:
                raise GameError("inteam")
            if self.db.execute("SELECT 1 FROM invites WHERE team=? AND pid=?", (team_id, pid)).fetchone() is None:
                raise GameError("gone")
            if self.db.execute("SELECT COUNT(*) FROM player WHERE team=?", (team_id,)).fetchone()[0] >= balance.TEAM_MAX:
                raise GameError("teamfull")
            p["team"] = team_id
            self.db.execute("DELETE FROM invites WHERE pid=?", (pid,))
            self._write(p)

    def leave_team(self, pid):
        with self._tx():
            p = self._read(pid)
            tid = p["team"]
            if not tid:
                raise GameError("noteam")
            p["team"] = 0
            self._write(p)
            rest = self.db.execute("SELECT id FROM player WHERE team=? ORDER BY rep DESC", (tid,)).fetchall()
            if not rest:
                self.db.execute("DELETE FROM teams WHERE id=?", (tid,))
                self.db.execute("DELETE FROM invites WHERE team=?", (tid,))
            else:
                self.db.execute("UPDATE teams SET founder=? WHERE id=? AND founder=?", (rest[0]["id"], tid, pid))

    def team_cash(self, pid, amount):
        """amount > 0 einzahlen (jeder), amount < 0 abheben (nur Gründer)."""
        with self._tx():
            p = self._read(pid)
            team = self.db.execute("SELECT * FROM teams WHERE id=?", (p["team"],)).fetchone() if p["team"] else None
            if team is None:
                raise GameError("noteam")
            if amount > 0:
                self._spend(p, amount)
                self.db.execute("UPDATE teams SET cash=cash+? WHERE id=?", (amount, team["id"]))
            else:
                if team["founder"] != pid:
                    raise GameError("notfounder")
                take = min(-amount, team["cash"])
                p["credits"] += take
                self.db.execute("UPDATE teams SET cash=cash-? WHERE id=?", (take, team["id"]))
            self._write(p)

    def team_ranking(self, limit=8):
        rows = self.db.execute(
            "SELECT t.name, COUNT(p.id) AS members, COALESCE(SUM(p.rep),0) AS rep FROM teams t"
            " LEFT JOIN player p ON p.team=t.id GROUP BY t.id ORDER BY rep DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    # --- Spielermarkt --------------------------------------------------------------------------
    def offer(self, pid, item_id, price):
        price = int(price)
        if price < 1 or price > 100000:
            raise GameError("badprice")
        with self._tx():
            p = self._read(pid)
            item = next((d for d in p["data"] if d["id"] == item_id), None)
            if item is None:
                raise GameError("gone")
            if self.db.execute("SELECT COUNT(*) FROM market WHERE seller=?", (pid,)).fetchone()[0] >= balance.MARKET_MAX:
                raise GameError("marketfull")
            p["data"].remove(item)
            end = time.localtime(self.clock() - 4 * 3600 + balance.MARKET_DAYS * 86400)
            self.db.execute("INSERT INTO market (seller, seller_name, item, price, exp) VALUES (?,?,?,?,?)",
                            (pid, p["name"], json.dumps(item), price, time.strftime("%Y-%m-%d", end)))
            self._write(p)

    def _give_item(self, p, item):
        room = balance.storage(p["comps"]["disk"]["lv"])
        if len(p["data"]) >= room:
            return False
        item = dict(item, id=p["next_id"])
        p["next_id"] += 1
        p["data"].append(item)
        return True

    def market_list(self):
        today = self._today()
        with self._tx():
            for row in self.db.execute("SELECT * FROM market WHERE exp<?", (today,)).fetchall():
                s = self._read(row["seller"])
                self._give_item(s, json.loads(row["item"]))
                self._write(s)
                self.db.execute("DELETE FROM market WHERE id=?", (row["id"],))
        rows = self.db.execute("SELECT * FROM market ORDER BY id DESC LIMIT 14").fetchall()
        return [dict(r, item=json.loads(r["item"])) for r in rows]

    def buy_offer(self, pid, offer_id):
        with self._tx():
            row = self.db.execute("SELECT * FROM market WHERE id=?", (offer_id,)).fetchone()
            if row is None:
                raise GameError("gone")
            if row["seller"] == pid:
                raise GameError("own")
            p = self._read(pid)
            self._spend(p, row["price"])
            if not self._give_item(p, json.loads(row["item"])):
                raise GameError("datafull")
            seller = self._read(row["seller"])
            seller["credits"] += int(row["price"] * (1 - balance.MARKET_FEE))
            seller["earned"] += int(row["price"] * (1 - balance.MARKET_FEE))
            self._write(seller)
            self._write(p)
            self.db.execute("DELETE FROM market WHERE id=?", (offer_id,))

    def cancel_offer(self, pid, offer_id):
        with self._tx():
            row = self.db.execute("SELECT * FROM market WHERE id=? AND seller=?", (offer_id, pid)).fetchone()
            if row is None:
                raise GameError("gone")
            p = self._read(pid)
            if not self._give_item(p, json.loads(row["item"])):
                raise GameError("datafull")
            self._write(p)
            self.db.execute("DELETE FROM market WHERE id=?", (offer_id,))

    # --- Datenschutz: Export und Löschen -------------------------------------------------------
    def export_player(self, pid):
        """Alles, was über diesen Hacker gespeichert ist, als Wörterbuch."""
        p = self._read(pid)
        mail = [dict(r) for r in self.db.execute("SELECT at, from_name, text FROM mail WHERE to_id=?", (pid,))]
        return {"spieler": p, "post": mail,
                "funk": [dict(r) for r in self.db.execute("SELECT at, text FROM chat WHERE who=?", (pid,))]}

    def delete_player(self, pid):
        """Löscht das Konto samt Post, Funk, Angeboten und Einladungen."""
        with self._tx():
            p = self._read(pid)
            tid = p["team"]
            self.db.execute("DELETE FROM player WHERE id=?", (pid,))
            for sql in ("DELETE FROM mail WHERE to_id=?", "DELETE FROM mail WHERE from_name=?",
                        "DELETE FROM chat WHERE who=?", "DELETE FROM market WHERE seller=?",
                        "DELETE FROM invites WHERE pid=?", "DELETE FROM attacks WHERE attacker=? OR target=?",
                        "DELETE FROM presence WHERE id=?"):
                args = (p["name"],) if "from_name" in sql else ((pid, pid) if "OR" in sql else (pid,))
                self.db.execute(sql, args)
            if tid:
                rest = self.db.execute("SELECT id FROM player WHERE team=? ORDER BY rep DESC", (tid,)).fetchall()
                if not rest:
                    self.db.execute("DELETE FROM teams WHERE id=?", (tid,))
                    self.db.execute("DELETE FROM invites WHERE team=?", (tid,))
                else:
                    self.db.execute("UPDATE teams SET founder=? WHERE id=? AND founder=?", (rest[0]["id"], tid, pid))

    def my_counts(self, pid):
        """Wie viel über diesen Hacker gespeichert ist (für die Anzeige 'Meine Daten')."""
        one = lambda sql, *a: self.db.execute(sql, a).fetchone()[0]       # noqa: E731
        return {"mail": one("SELECT COUNT(*) FROM mail WHERE to_id=?", pid),
                "chat": one("SELECT COUNT(*) FROM chat WHERE who=?", pid),
                "offers": one("SELECT COUNT(*) FROM market WHERE seller=?", pid)}
