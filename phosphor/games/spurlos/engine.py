"""Spielstand und Regeln von Spurlos. Alle Änderungen laufen in einer SQLite-Transaktion (BEGIN IMMEDIATE):
so können mehrere Nodes gleichzeitig spielen, ohne dass Aktionen verloren gehen."""
import contextlib
import json
import random
import re
import sqlite3
import time

import balance
import world

SCHEMA = 4
KINDS = ("steal", "delete", "transfer")
JSON_COLS = ("comps", "tools", "board", "active", "report", "data", "knowledge", "defense", "campaign")
CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")


class GameError(Exception):
    """Regelverstoß; Text ist ein Schlüssel aus texts.py."""

    def __init__(self, key, **kw):
        Exception.__init__(self, key)
        self.key, self.kw = key, kw


def clean(text, limit=20):
    text = CTRL.sub("", str(text)).strip()
    return text[:limit]


def player_id(handle):
    return re.sub(r"[^a-z0-9_-]", "", str(handle).lower())[:24] or "gast"


def rank_key(rep):
    key = balance.RANKS[0][1]
    for need, name in balance.RANKS:
        if rep >= need:
            key = name
    return key


def max_diff(rep):
    best = 1
    for diff in range(1, len(balance.REP_FOR_DIFF)):
        if rep >= balance.REP_FOR_DIFF[diff]:
            best = diff
    return best


def new_comps():
    return {k: {"lv": 1, "cond": 100} for k in balance.COMPONENTS}


class Game:
    def __init__(self, path, rng=None, clock=time.time):
        self.rng = rng or random.Random()
        self.clock = clock
        self.db = sqlite3.connect(str(path), timeout=15, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.execute("PRAGMA journal_mode=WAL")
        except sqlite3.DatabaseError:
            pass
        with self._tx():
            self.db.execute("""CREATE TABLE IF NOT EXISTS player (
                id TEXT PRIMARY KEY, name TEXT, day TEXT DEFAULT '', actions INTEGER DEFAULT 30,
                credits INTEGER DEFAULT 150, rep INTEGER DEFAULT 0, suspicion INTEGER DEFAULT 0,
                open_logs INTEGER DEFAULT 0, comps TEXT, tools TEXT, board TEXT DEFAULT '[]',
                active TEXT DEFAULT '[]', done INTEGER DEFAULT 0, busted INTEGER DEFAULT 0,
                earned INTEGER DEFAULT 0, calm INTEGER DEFAULT 0, report TEXT DEFAULT '[]')""")
            self.db.execute("""CREATE TABLE IF NOT EXISTS presence (
                id TEXT PRIMARY KEY, name TEXT, node TEXT, seen REAL)""")
            self.db.execute("""CREATE TABLE IF NOT EXISTS news (
                id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL, text TEXT)""")
            self.db.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)")
            cols = {r["name"] for r in self.db.execute("PRAGMA table_info(player)")}
            for col, ddl in (("data", "TEXT DEFAULT '[]'"), ("knowledge", "TEXT DEFAULT '{}'"),
                             ("next_id", "INTEGER DEFAULT 1"), ("defense", "TEXT DEFAULT '{\"pass\": 1}'"),
                             ("team", "INTEGER DEFAULT 0"), ("relay", "INTEGER DEFAULT 0"),
                             ("created", "TEXT DEFAULT ''"), ("campaign", "TEXT DEFAULT '{}'"),
                             ("pages", "INTEGER DEFAULT 0"), ("seen_season", "INTEGER DEFAULT 0")):
                if col not in cols:
                    self.db.execute("ALTER TABLE player ADD COLUMN %s %s" % (col, ddl))
            self.db.execute("INSERT OR REPLACE INTO meta VALUES ('schema', ?)", (str(SCHEMA),))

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

    # --- Lesen und Schreiben -------------------------------------------------------------------
    def _today(self):
        return time.strftime("%Y-%m-%d", time.localtime(self.clock() - 4 * 3600))

    def _read(self, pid):
        row = self.db.execute("SELECT * FROM player WHERE id=?", (pid,)).fetchone()
        if row is None:
            raise GameError("noplayer")
        p = dict(row)
        for k in JSON_COLS:
            p[k] = json.loads(p[k])
        return p

    def _write(self, p):
        data = dict(p)
        for k in JSON_COLS:
            data[k] = json.dumps(p[k])
        cols = [k for k in data if k != "id"]
        self.db.execute("UPDATE player SET %s WHERE id=?" % ", ".join(k + "=?" for k in cols),
                        [data[k] for k in cols] + [p["id"]])

    def player(self, pid):
        return self._read(pid)

    # --- Anmeldung und Tageswechsel ------------------------------------------------------------
    def login(self, pid, name):
        """Legt den Spieler an und führt den Tageswechsel aus. Gibt den Spieler zurück."""
        with self._tx():
            if self.db.execute("SELECT 1 FROM player WHERE id=?", (pid,)).fetchone() is None:
                self.db.execute(
                    "INSERT INTO player (id, name, comps, tools, credits, actions) VALUES (?,?,?,?,?,?)",
                    (pid, clean(name) or pid, json.dumps(new_comps()), json.dumps({"pass": 1, "logs": 1}),
                     balance.START_CREDITS, balance.DAILY_ACTIONS))
            p = self._read(pid)
            p["name"] = clean(name) or p["name"]
            if not p["created"]:
                p["created"] = self._today()
            self._new_day(p)
            self._write(p)
            return p

    def _new_day(self, p):
        today = self._today()
        if p["day"] == today:
            return
        first = p["day"] == ""
        if not first:
            carry = min(p["actions"] // 2, balance.MAX_CARRY)
            p["actions"] = balance.DAILY_ACTIONS + carry
            p["suspicion"] = max(0, p["suspicion"] - 10)
            report = []
            bill = int(balance.power_bill([c["lv"] for c in p["comps"].values()]) * self.bill_factor())
            if bill:
                paid = min(bill, p["credits"])
                p["credits"] -= paid
                report.append(["bill", paid])
            for _ in range(p["open_logs"]):
                if self.rng.random() < 0.2:
                    fine = min(p["credits"], max(balance.FINE_MIN, int(p["credits"] * 0.1)))
                    p["credits"] -= fine
                    p["suspicion"] += 10
                    p["rep"] = max(0, p["rep"] - 2)
                    report.append(["inquiry", fine])
            if p["open_logs"]:
                p["open_logs"] = 0
            if p["suspicion"] >= balance.RAID_SUSPICION and self.rng.random() < balance.RAID_CHANCE:
                lost = int(p["credits"] * balance.RAID_LOSS)
                p["credits"] -= lost
                p["actions"] = 0
                report.append(["raid", lost])
            p["report"] = p["report"] + report
            old = p["active"]
            kept = [c for c in old if c["due"] >= today]
            for c in old:
                if c["due"] < today:
                    p["rep"] = max(0, p["rep"] - 1)
                    p["report"].append(["expired", c["server"]])
            p["active"] = kept
            gone = [d for d in p["data"] if d["exp"] < today]
            if gone:
                p["data"] = [d for d in p["data"] if d["exp"] >= today]
                p["report"].append(["dataexp", len(gone)])
        p["day"] = today
        p["board"] = self._make_board(p)

    def bill_factor(self):
        return 1.0

    def _on_pages(self, p, n):
        p["pages"] += n

    def _make_board(self, p):
        rng = random.Random("%s|%s" % (p["id"], p["day"]))
        top = max_diff(p["rep"])
        net = p["comps"]["net"]["lv"]
        pool = [s for s in world.reachable(net) if s["diff"] <= top]
        board = []
        for i in range(5):
            if not pool:
                break
            s = rng.choice(pool)
            diff = s["diff"]
            reward = int(balance.REWARD[diff] * rng.uniform(0.85, 1.2))
            board.append({"id": "%s-%d" % (p["day"], i), "kind": rng.choice(KINDS), "server": s["key"],
                          "diff": diff, "reward": reward, "rep": balance.REP_GAIN[diff], "days": 3})
        return board

    def take_report(self, pid):
        with self._tx():
            p = self._read(pid)
            report, p["report"] = p["report"], []
            self._write(p)
            return report

    # --- Rechner -------------------------------------------------------------------------------
    def today(self):
        return self._today()

    def price(self, base, key):
        """Tagespreis: Index +-15 % je Ware, bei Ausverkauf -20 %."""
        idx = random.Random("price|%s|%s" % (self._today(), key)).uniform(0.85, 1.15)
        if world.event_for(self._today())["kind"] == "sale":
            idx *= 0.8
        return max(1, int(round(base * idx)))

    def _spend(self, p, credits=0, actions=0):
        if p["credits"] < credits:
            raise GameError("nocredits", need=credits)
        if p["actions"] < actions:
            raise GameError("noactions")
        p["credits"] -= credits
        p["actions"] -= actions

    def buy_component(self, pid, comp):
        if comp not in balance.COMPONENTS:
            raise GameError("unknown")
        with self._tx():
            p = self._read(pid)
            c = p["comps"][comp]
            if c["lv"] >= balance.MAX_LEVEL:
                raise GameError("maxlevel")
            new = c["lv"] + 1
            low = min(x["lv"] for x in p["comps"].values())
            if new > low + 2 and comp != min(p["comps"], key=lambda k: p["comps"][k]["lv"]):
                raise GameError("bottleneck")
            self._spend(p, self.price(balance.component_cost(new), comp))
            c["lv"], c["cond"] = new, 100
            self._write(p)
            return new

    def build_component(self, pid, comp):
        """Basteln: halbe Kosten, 2 Aktionen, kann scheitern (dann ist die Hälfte der Teile weg).
        Gibt (Erfolg, neue Stufe) zurück."""
        if comp not in balance.COMPONENTS:
            raise GameError("unknown")
        with self._tx():
            p = self._read(pid)
            c = p["comps"][comp]
            if c["lv"] >= balance.MAX_LEVEL:
                raise GameError("maxlevel")
            new = c["lv"] + 1
            low = min(x["lv"] for x in p["comps"].values())
            if new > low + 2 and comp != min(p["comps"], key=lambda k: p["comps"][k]["lv"]):
                raise GameError("bottleneck")
            parts = int(self.price(balance.component_cost(new), comp) * balance.BUILD_SHARE)
            self._spend(p, parts, balance.BUILD_ACTIONS)
            ok = self.rng.random() < balance.build_chance(new)
            if ok:
                c["lv"], c["cond"] = new, 100
            else:
                p["credits"] += parts // 2
            self._write(p)
            return ok, c["lv"]

    def buy_tool(self, pid, tool):
        if tool not in balance.TOOLS:
            raise GameError("unknown")
        with self._tx():
            p = self._read(pid)
            new = p["tools"].get(tool, 0) + 1
            if new > balance.MAX_TOOL:
                raise GameError("maxlevel")
            self._spend(p, self.price(balance.tool_cost(new), tool))
            p["tools"][tool] = new
            self._write(p)
            return new

    def repair(self, pid, comp):
        with self._tx():
            p = self._read(pid)
            c = p["comps"][comp]
            missing = 100 - c["cond"]
            if missing <= 0:
                raise GameError("nowear")
            self._spend(p, balance.repair_cost(c["lv"], missing), 1)
            c["cond"] = 100
            self._write(p)

    def set_calm(self, pid, calm):
        with self._tx():
            p = self._read(pid)
            p["calm"] = 1 if calm else 0
            self._write(p)

    # --- Aufträge ------------------------------------------------------------------------------
    def accept(self, pid, cid):
        with self._tx():
            p = self._read(pid)
            if len(p["active"]) >= balance.MAX_ACTIVE_CONTRACTS:
                raise GameError("toomany")
            c = next((x for x in p["board"] if x["id"] == cid), None)
            if c is None:
                raise GameError("gone")
            if p["suspicion"] >= 60 and c["diff"] > 3:
                raise GameError("hot")
            p["board"] = [x for x in p["board"] if x["id"] != cid]
            end = time.localtime(self.clock() - 4 * 3600 + c["days"] * 86400)
            c = dict(c, due=time.strftime("%Y-%m-%d", end))
            p["active"].append(c)
            self._write(p)
            return c

    def accept_campaign(self, pid, key):
        """Nächsten Schritt einer Konzern-Kampagne annehmen."""
        steps = world.CAMPAIGNS.get(key)
        if steps is None:
            raise GameError("unknown")
        with self._tx():
            p = self._read(pid)
            step = p["campaign"].get(key, 0)
            if step >= len(steps):
                raise GameError("campdone")
            if any(c.get("campaign") for c in p["active"]):
                raise GameError("campbusy")
            if len(p["active"]) >= balance.MAX_ACTIVE_CONTRACTS:
                raise GameError("toomany")
            skey, kind = steps[step]
            s = world.SERVERS[skey]
            if p["rep"] < balance.REP_FOR_DIFF[s["diff"]]:
                raise GameError("camprep", need=balance.REP_FOR_DIFF[s["diff"]])
            if p["comps"]["net"]["lv"] < s["need"]:
                raise GameError("noreach")
            end = time.localtime(self.clock() - 4 * 3600 + 6 * 86400)
            c = {"id": "c-%s-%d" % (key, step), "kind": kind, "server": skey, "diff": s["diff"],
                 "reward": int(balance.REWARD[s["diff"]] * balance.CAMPAIGN_REWARD), "rep": balance.REP_GAIN[s["diff"]] * 2,
                 "days": 6, "due": time.strftime("%Y-%m-%d", end), "campaign": key, "step": step,
                 "pages": world.campaign_pages(step, len(steps))}
            p["active"].append(c)
            self._write(p)
            return c

    def probe(self, pid, skey):
        """Server untersuchen: kostet eine Aktion, liefert die Sicherungen."""
        s = world.SERVERS.get(skey)
        if s is None:
            raise GameError("unknown")
        with self._tx():
            p = self._read(pid)
            if p["comps"]["net"]["lv"] < s["need"]:
                raise GameError("noreach")
            self._spend(p, 0, balance.SCAN_COST)
            sec = balance.security_for(s["diff"])
            p["knowledge"][skey] = {"sec": sec, "src": "probe"}
            self._write(p)
        return sec

    # --- Einbruch ------------------------------------------------------------------------------
    def begin_hack(self, pid, skey, chain):
        """Zieht Aktionen und Relaisgebühren ab. Gibt (Spieler, Server, Auftrag oder None) zurück."""
        s = world.SERVERS.get(skey)
        if s is None:
            raise GameError("unknown")
        with self._tx():
            p = self._read(pid)
            net = p["comps"]["net"]["lv"]
            if net < s["need"]:
                raise GameError("noreach")
            if len(chain) > world.max_hops(net):
                raise GameError("chain")
            self._spend(p, balance.HOP_FEE * len(chain), balance.SCENE_COST)
            contract = next((c for c in p["active"] if c["server"] == skey), None)
            for k in ("cpu", "ram", "net"):                       # Verschleiß beim Einsatz
                p["comps"][k]["cond"] = max(0, p["comps"][k]["cond"] - 2)
            login = next((d for d in p["data"] if d["kind"] == "login" and d["server"] == skey), None)
            if login:
                p["data"].remove(login)
            p["knowledge"][skey] = {"sec": balance.security_for(s["diff"]), "src": "probe"}
            self._write(p)
            extras = {"login": bool(login), "factor": world.trace_factor(self._today(), s)}
            return p, s, contract, extras

    def end_hack(self, pid, skey, result, chain_len):
        """Verbucht den Ausgang einer Szene. Gibt eine Zusammenfassung zurück."""
        s = world.SERVERS[skey]
        out = {"credits": 0, "rep": 0, "fine": 0, "open_logs": result["open_logs"], "busted": result["busted"],
               "contract": None}
        with self._tx():
            p = self._read(pid)
            c = next((x for x in p["active"] if x["server"] == skey), None)
            if result["busted"]:
                fine = min(p["credits"], max(balance.FINE_MIN, int(p["credits"] * balance.FINE_SHARE)))
                loss = min(p["rep"], s["diff"] * 2)
                p["credits"] -= fine
                p["rep"] -= loss
                p["suspicion"] += 25
                p["busted"] += 1
                if c:
                    p["active"].remove(c)
                out.update(fine=fine, rep=-loss)
                self._news(p["name"], "busted", skey)
            else:
                p["open_logs"] += result["open_logs"]
                if result["acted"]:
                    p["suspicion"] += 3 + s["diff"] * 2 + result["open_logs"] * 2
                    if c:
                        reward = c["reward"] * (balance.CALM_REWARD if p["calm"] else 1)
                        reward = int(reward)
                        p["credits"] += reward
                        p["earned"] += reward
                        p["rep"] += c["rep"]
                        p["done"] += 1
                        p["active"].remove(c)
                        out.update(credits=reward, rep=c["rep"], contract=c)
                        if c.get("campaign"):
                            p["campaign"][c["campaign"]] = c["step"] + 1
                            self._on_pages(p, c["pages"])
                            out["pages"] = c["pages"]
                        self._news(p["name"], "done", skey)
                    else:
                        loot = balance.REWARD[s["diff"]] // 5
                        p["credits"] += loot
                        p["earned"] += loot
                        out["credits"] = loot
                    out["gained"] = self._gain_data(p, s)
            p["suspicion"] = min(100, p["suspicion"])
            self._write(p)
            out["suspicion"] = p["suspicion"]
        return out

    def _gain_data(self, p, s):
        """Nach einem Einbruch: Geheimdaten (ab Stufe 2) und manchmal Zugangsdaten. Gibt die Arten zurück."""
        kinds = []
        if s["diff"] >= 2:
            kinds.append("secret")
        if self.rng.random() < balance.LOGIN_CHANCE:
            kinds.append("login")
        room = balance.storage(p["comps"]["disk"]["lv"])
        for kind in kinds:
            while len(p["data"]) >= room:
                p["data"].pop(0)                                   # das Älteste fällt heraus
            end = time.localtime(self.clock() - 4 * 3600 + balance.DATA_DAYS[kind] * 86400)
            p["data"].append({"id": p["next_id"], "kind": kind, "server": s["key"],
                              "exp": time.strftime("%Y-%m-%d", end)})
            p["next_id"] += 1
        return kinds

    def data_value(self, item):
        diff = world.SERVERS[item["server"]]["diff"]
        demand = random.Random("demand|%s|%s" % (self._today(), item["server"])).uniform(0.7, 1.3)
        value = balance.secret_value(diff) * demand
        if item["kind"] == "login":
            value *= balance.LOGIN_SHARE
        return int(value)

    def sell_data(self, pid, item_id):
        with self._tx():
            p = self._read(pid)
            item = next((d for d in p["data"] if d["id"] == item_id), None)
            if item is None:
                raise GameError("gone")
            value = self.data_value(item)
            p["data"].remove(item)
            p["credits"] += value
            p["earned"] += value
            self._write(p)
            return value

    def buy_rumor(self, pid):
        """Kneipe: ein Gerücht über die Sicherungen eines Servers (zu 80 % wahr)."""
        with self._tx():
            p = self._read(pid)
            free = world.event_for(self._today())["kind"] == "rumors"
            self._spend(p, 0 if free else balance.RUMOR_COST, 1)
            net = p["comps"]["net"]["lv"]
            pool = [s for s in world.reachable(net) if p["knowledge"].get(s["key"], {}).get("src") != "probe"]
            if not pool:
                raise GameError("nothing")
            s = self.rng.choice(pool)
            sec = balance.security_for(s["diff"])
            if self.rng.random() > balance.RUMOR_TRUTH:
                fake = self.rng.choice(list(sec))
                sec[fake] = max(1, sec[fake] + self.rng.choice((-1, 1)))
            p["knowledge"][s["key"]] = {"sec": sec, "src": "rumor"}
            self._write(p)
            return s["key"], sec

    def _news(self, name, kind, server):
        self.db.execute("INSERT INTO news (at, text) VALUES (?, ?)",
                        (self.clock(), json.dumps([kind, name, server])))
        self.db.execute("DELETE FROM news WHERE id <= (SELECT MAX(id) FROM news) - 30")

    def news(self, limit=4):
        rows = self.db.execute("SELECT text FROM news ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [json.loads(r["text"]) for r in rows]

    # --- Mitspieler ----------------------------------------------------------------------------
    def heartbeat(self, pid, name, node):
        with self._tx():
            self.db.execute("INSERT OR REPLACE INTO presence VALUES (?,?,?,?)", (pid, name, str(node), self.clock()))

    def leave(self, pid):
        with self._tx():
            self.db.execute("DELETE FROM presence WHERE id=?", (pid,))

    def online(self):
        rows = self.db.execute("SELECT name FROM presence WHERE seen > ? ORDER BY name",
                               (self.clock() - 90,)).fetchall()
        return [r["name"] for r in rows]

    def ranking(self, limit=15):
        online = set(self.online())
        rows = self.db.execute("SELECT name, rep, done, busted, earned FROM player ORDER BY rep DESC, earned DESC, name"
                               " LIMIT ?", (limit,)).fetchall()
        return [dict(r, online=r["name"] in online) for r in rows]

    def sole_session(self, pid, node):
        """True, wenn dieses Handle nicht schon auf einem anderen Node spielt."""
        row = self.db.execute("SELECT node, seen FROM presence WHERE id=?", (pid,)).fetchone()
        return row is None or str(row["node"]) == str(node) or row["seen"] < self.clock() - 90
