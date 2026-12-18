import json
import random
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ADDON))

import art              # noqa: E402
import balance          # noqa: E402
import engine           # noqa: E402
import install          # noqa: E402
import scene as scenemod  # noqa: E402
import season           # noqa: E402
import spurlos          # noqa: E402
import term as termmod  # noqa: E402
import texts            # noqa: E402
import world            # noqa: E402


class Clock:
    now = 1_800_000_000.0

    def __call__(self):
        return self.now


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.clock = Clock()
        self.game = season.Season(Path(self.tmp.name) / "t.db", rng=random.Random(1), clock=self.clock)

    def tearDown(self):
        self.game.close()
        self.tmp.cleanup()


class TestBalance(unittest.TestCase):
    def test_costs_grow(self):
        costs = [balance.component_cost(n) for n in range(1, 11)]
        self.assertEqual(costs, sorted(costs))
        self.assertEqual(costs[0], 40)
        self.assertEqual(costs[-1], 4000)
        self.assertEqual(len(balance.TOOLS), 6)

    def test_security_by_difficulty(self):
        self.assertEqual(set(balance.security_for(1)), {"pass"})
        self.assertEqual(set(balance.security_for(4)), {"pass", "fire", "mon", "enc"})

    def test_tool_time_falls_with_cpu(self):
        self.assertGreater(balance.tool_seconds(3, 1), balance.tool_seconds(3, 5))
        self.assertGreater(balance.tool_seconds(3, 3, 20), balance.tool_seconds(3, 3, 100))

    def test_start_budget_buys_first_tool_not_everything(self):
        self.assertLess(balance.START_CREDITS, balance.component_cost(2) + balance.component_cost(2))


class TestScene(unittest.TestCase):
    def make(self, skey="kiosk", tools=None, chain=1, cpu=1, ram=2, susp=0, calm=False):
        comps = {k: {"lv": 1, "cond": 100} for k in balance.COMPONENTS}
        comps["cpu"]["lv"], comps["ram"]["lv"] = cpu, ram
        return scenemod.Scene(world.SERVERS[skey], "steal", tools or {"pass": 1, "logs": 1}, comps, chain, susp,
                              calm, 0.0)

    def test_easy_server_full_run_without_trace(self):
        sc = self.make()
        self.assertIsNone(sc.start_tool("pass", 0))
        sc.tick(10)
        self.assertTrue(sc.can_act())
        self.assertIsNone(sc.act(10))
        sc.tick(16)
        self.assertTrue(sc.acted)
        self.assertTrue(sc.traced_started)               # kein Monitor: Alarm erst nach der Aktion
        self.assertIsNone(sc.start_tool("logs", 16))
        sc.tick(23)
        self.assertEqual(sc.logs, 0)
        self.assertFalse(sc.busted)

    def test_slow_cleanup_gets_busted(self):
        sc = self.make(chain=3)
        sc.start_tool("pass", 0)
        sc.tick(10)
        sc.act(10)
        sc.tick(16)
        sc.tick(16 + sc.trace_total + 1)
        self.assertTrue(sc.busted)
        self.assertTrue(sc.finished)

    def test_weak_tool_rejected(self):
        sc = self.make("stahl", tools={"pass": 2, "fire": 1})
        self.assertIsNone(sc.start_tool("pass", 0))
        self.assertIsNone(sc.start_tool("fire", 0))
        sc3 = self.make("stahl", tools={"pass": 1})
        self.assertEqual(sc3.start_tool("pass", 0), "weak")
        sc2 = self.make("spark", tools={"pass": 1})
        self.assertEqual(sc2.start_tool("pass", 0), "weak")

    def test_slots_limit_parallel_tools(self):
        sc = self.make("stahl", tools={"pass": 2, "fire": 1}, ram=1)
        self.assertIsNone(sc.start_tool("pass", 0))
        self.assertEqual(sc.start_tool("fire", 0), "slots")

    def test_monitor_starts_trace_and_blocker_pauses(self):
        sc = self.make("lager", tools={"pass": 3, "fire": 2, "mon": 2, "logs": 1}, ram=3, chain=0)
        self.assertTrue(sc.traced_started)
        sc.start_tool("mon", 0)
        sc.tick(10)
        before = sc.trace_elapsed
        sc.tick(10 + 30)                                  # Monitor ist 45 s ruhig
        self.assertEqual(sc.trace_elapsed, before + 0.0 if sc.pause_until > 40 else sc.trace_elapsed)
        self.assertGreater(sc.pause_until, 40)

    def test_cut_restarts_trace(self):
        sc = self.make("lager", tools={"pass": 3}, chain=3)
        sc.tick(20)
        self.assertGreater(sc.trace_elapsed, 0)
        self.assertTrue(sc.cut(20))
        self.assertEqual(sc.chain_len, 2)
        self.assertEqual(sc.trace_elapsed, 0.0)

    def test_calm_slows_trace(self):
        self.assertAlmostEqual(self.make(calm=True).per_hop, self.make().per_hop * 2)

    def test_disconnect_reports_open_logs(self):
        sc = self.make(chain=2)
        sc.disconnect()
        self.assertEqual(sc.result()["open_logs"], 3)


class TestEngine(Base):
    def test_login_creates_and_board_matches_reach(self):
        p = self.game.login("anna", "Anna")
        self.assertEqual(p["actions"], 30)
        self.assertTrue(p["board"])
        for c in p["board"]:
            self.assertLessEqual(world.SERVERS[c["server"]]["need"], 1)
            self.assertEqual(c["diff"], world.SERVERS[c["server"]]["diff"])

    def test_new_day_carry_bill_and_logs(self):
        self.game.login("anna", "Anna")
        with self.game._tx():
            p = self.game._read("anna")
            p["actions"], p["open_logs"], p["credits"] = 20, 30, 1000
            self.game._write(p)
        self.clock.now += 86400
        p = self.game.login("anna", "Anna")
        self.assertEqual(p["actions"], 40)
        self.assertEqual(p["open_logs"], 0)
        self.assertLess(p["credits"], 1000)
        self.assertTrue(self.game.take_report("anna"))

    def test_buy_component_and_bottleneck(self):
        self.game.login("anna", "Anna")
        with self.game._tx():
            p = self.game._read("anna")
            p["credits"] = 100000
            self.game._write(p)
        self.assertEqual(self.game.buy_component("anna", "cpu"), 2)
        self.assertEqual(self.game.buy_component("anna", "cpu"), 3)
        with self.assertRaises(engine.GameError) as cm:
            self.game.buy_component("anna", "cpu")
        self.assertEqual(cm.exception.key, "bottleneck")

    def test_no_money_no_purchase(self):
        self.game.login("anna", "Anna")
        with self.assertRaises(engine.GameError):
            self.game.buy_component("anna", "net")
        self.assertEqual(self.game.player("anna")["comps"]["net"]["lv"], 1)

    def test_accept_limit(self):
        self.game.login("anna", "Anna")
        board = self.game.player("anna")["board"]
        for c in board[:3]:
            self.game.accept("anna", c["id"])
        with self.assertRaises(engine.GameError) as cm:
            self.game.accept("anna", board[3]["id"])
        self.assertEqual(cm.exception.key, "toomany")

    def test_hack_flow_pays_contract(self):
        self.game.login("anna", "Anna")
        c = self.game.player("anna")["board"][0]
        self.game.accept("anna", c["id"])
        p, s, contract, extras = self.game.begin_hack("anna", c["server"], [0])
        self.assertEqual(p["actions"], 30 - balance.SCENE_COST)
        out = self.game.end_hack("anna", c["server"], {"acted": True, "busted": False, "open_logs": 0,
                                                       "seconds": 20, "cuts": 0}, 1)
        self.assertEqual(out["credits"], c["reward"])
        after = self.game.player("anna")
        self.assertEqual(after["done"], 1)
        self.assertEqual(after["active"], [])
        self.assertEqual(after["rep"], c["rep"])

    def test_busted_costs_and_logs(self):
        self.game.login("anna", "Anna")
        before = self.game.player("anna")["credits"]
        self.game.begin_hack("anna", "kiosk", [])
        out = self.game.end_hack("anna", "kiosk", {"acted": True, "busted": True, "open_logs": 1, "seconds": 9,
                                                    "cuts": 0}, 0)
        self.assertGreater(out["fine"], 0)
        p = self.game.player("anna")
        self.assertEqual(p["credits"], before - out["fine"])
        self.assertEqual(p["busted"], 1)
        self.assertGreaterEqual(p["suspicion"], 25)

    def test_open_logs_recorded(self):
        self.game.login("anna", "Anna")
        self.game.begin_hack("anna", "kiosk", [0])
        self.game.end_hack("anna", "kiosk", {"acted": True, "busted": False, "open_logs": 2, "seconds": 9,
                                              "cuts": 0}, 1)
        self.assertEqual(self.game.player("anna")["open_logs"], 2)

    def test_region_needs_network_card(self):
        self.game.login("anna", "Anna")
        with self.assertRaises(engine.GameError) as cm:
            self.game.begin_hack("anna", "stahl", [])
        self.assertEqual(cm.exception.key, "noreach")
        with self.assertRaises(engine.GameError):
            self.game.begin_hack("anna", "kiosk", list(range(5)))

    def test_ranking_and_presence(self):
        self.game.login("anna", "Anna")
        self.game.login("bert", "Bert")
        self.game.heartbeat("anna", "Anna", 1)
        self.assertEqual(self.game.online(), ["Anna"])
        self.assertTrue(self.game.sole_session("anna", 1))
        self.assertFalse(self.game.sole_session("anna", 2))
        self.clock.now += 200
        self.assertEqual(self.game.online(), [])
        self.assertEqual(len(self.game.ranking()), 2)

    def test_names_are_sanitised(self):
        p = self.game.login("x", "Ev\x1b[2Jil\x00")
        self.assertNotIn("\x1b", p["name"])
        self.assertEqual(engine.player_id("A/b c;"), "abc")

    def test_two_nodes_do_not_lose_credits(self):
        self.game.login("anna", "Anna")
        path = Path(self.tmp.name) / "t.db"
        errors = []

        def work():
            g = engine.Game(path, rng=random.Random(2), clock=self.clock)
            try:
                for _ in range(10):
                    with g._tx():
                        p = g._read("anna")
                        p["credits"] += 1
                        g._write(p)
            except Exception as exc:                     # pragma: no cover
                errors.append(exc)
            finally:
                g.close()

        threads = [threading.Thread(target=work) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(self.game.player("anna")["credits"], balance.START_CREDITS + 40)


class TestStage2(Base):
    def rich(self, **extra):
        self.game.login("anna", "Anna")
        with self.game._tx():
            p = self.game._read("anna")
            p["credits"] = 100000
            p.update(extra)
            self.game._write(p)

    def hack_ok(self, skey="kiosk"):
        self.game.begin_hack("anna", skey, [0])
        return self.game.end_hack("anna", skey, {"acted": True, "busted": False, "open_logs": 0, "seconds": 9,
                                                  "cuts": 0}, 1)

    def test_world_has_24_servers_with_texts(self):
        self.assertEqual(len(world.SERVERS), 24)
        self.assertEqual(len(world.REGIONS), 6)

    def test_data_gain_sell_and_storage(self):
        self.rich(comps=dict(engine.new_comps(), net={"lv": 3, "cond": 100}))
        self.game.rng = random.Random(3)
        got = []
        for _ in range(8):
            got += self.hack_ok("stahl").get("gained", [])
        self.assertIn("secret", got)
        p = self.game.player("anna")
        self.assertLessEqual(len(p["data"]), balance.storage(1))
        before = p["credits"]
        value = self.game.sell_data("anna", p["data"][0]["id"])
        self.assertGreater(value, 0)
        self.assertEqual(self.game.player("anna")["credits"], before + value)
        with self.assertRaises(engine.GameError):
            self.game.sell_data("anna", 99999)

    def test_login_data_is_consumed_and_opens_password(self):
        self.rich(data=[{"id": 1, "kind": "login", "server": "kiosk", "exp": "2999-01-01"}], next_id=2)
        p, s, c, extras = self.game.begin_hack("anna", "kiosk", [])
        self.assertTrue(extras["login"])
        self.assertEqual(self.game.player("anna")["data"], [])
        comps = engine.new_comps()
        sc = scenemod.Scene(s, "steal", p["tools"], comps, 0, 0, False, 0.0, login=extras["login"])
        self.assertTrue(sc.can_act())

    def test_old_data_expires(self):
        self.rich(data=[{"id": 1, "kind": "secret", "server": "stahl", "exp": "2000-01-01"}])
        self.clock.now += 86400
        p = self.game.login("anna", "Anna")
        self.assertEqual(p["data"], [])
        self.assertIn(["dataexp", 1], self.game.take_report("anna"))

    def test_rumor_reveals_and_probe_overrides(self):
        self.rich()
        key, sec = self.game.buy_rumor("anna")
        self.assertEqual(self.game.player("anna")["knowledge"][key]["src"], "rumor")
        self.assertEqual(self.game.player("anna")["credits"], 100000 - balance.RUMOR_COST)
        self.game.probe("anna", key)
        self.assertEqual(self.game.player("anna")["knowledge"][key]["src"], "probe")

    def test_rumor_truth_rate(self):
        self.rich(actions=1000, credits=10**6)
        true = 0
        for _ in range(200):
            key, sec = self.game.buy_rumor("anna")
            true += sec == balance.security_for(world.SERVERS[key]["diff"])
            with self.game._tx():
                p = self.game._read("anna")
                p["knowledge"] = {}
                self.game._write(p)
        self.assertGreater(true, 140)
        self.assertLess(true, 195)

    def test_build_success_and_failure_costs(self):
        self.rich()
        wins = fails = 0
        for seed in range(30):
            self.game.rng = random.Random(seed)
            with self.game._tx():
                p = self.game._read("anna")
                p["comps"]["cpu"] = {"lv": 3, "cond": 100}
                p["comps"]["ram"] = {"lv": 3, "cond": 100}
                p["comps"]["disk"] = {"lv": 3, "cond": 100}
                p["comps"]["net"] = {"lv": 3, "cond": 100}
                p["comps"]["case"] = {"lv": 3, "cond": 100}
                p["comps"]["shield"] = {"lv": 3, "cond": 100}
                p["credits"], p["actions"] = 100000, 30
                self.game._write(p)
            ok, lv = self.game.build_component("anna", "cpu")
            p = self.game.player("anna")
            self.assertEqual(p["actions"], 30 - balance.BUILD_ACTIONS)
            wins += ok
            fails += not ok
            self.assertEqual(lv, 4 if ok else 3)
        self.assertGreater(wins, 0)
        self.assertGreater(fails, 0)

    def test_prices_stable_per_day_and_bounded(self):
        a = self.game.price(1000, "cpu")
        self.assertEqual(a, self.game.price(1000, "cpu"))
        for d in range(60):
            self.clock.now += 86400
            self.assertTrue(600 <= self.game.price(1000, "cpu") <= 1200)

    def test_events_are_deterministic(self):
        self.assertEqual(world.event_for("2026-12-18"), world.event_for("2026-12-18"))
        kinds = {world.event_for("2026-01-%02d" % d)["kind"] for d in range(1, 29)}
        self.assertTrue({"blackout", "audit", "sale", "rumors", "none"} <= kinds)

    def test_event_factor_only_in_region(self):
        for d in range(1, 40):
            day = "2026-02-%02d" % d if d < 29 else "2026-03-%02d" % (d - 28)
            ev = world.event_for(day)
            if ev["kind"] == "blackout":
                other = next(s for s in world.SERVERS.values() if s["region"] != ev["region"])
                inside = next(s for s in world.SERVERS.values() if s["region"] == ev["region"])
                self.assertEqual(world.trace_factor(day, other), 1.0)
                self.assertEqual(world.trace_factor(day, inside), 1.5)
                return
        self.fail("kein Stromausfall gefunden")

    def test_whisperer_slows_trace_and_riddle(self):
        comps = engine.new_comps()
        base = scenemod.Scene(world.SERVERS["kiosk"], "steal", {"pass": 1}, comps, 1, 0, False, 0.0).per_hop
        whisp = scenemod.Scene(world.SERVERS["kiosk"], "steal", {"pass": 1, "whisper": 3}, comps, 1, 0, False,
                               0.0).per_hop
        self.assertAlmostEqual(whisp, base * 1.3)
        sc = scenemod.Scene(world.SERVERS["lager"], "steal", {"pass": 3}, comps, 1, 0, False, 0.0)
        before = sc.trace_elapsed
        sc.penalty(8)
        self.assertEqual(sc.trace_elapsed, before + 8)
        self.assertTrue(sc.force_open("pass"))
        self.assertFalse(sc.force_open("pass"))

    def test_ui_data_bar_and_pages(self):
        self.rich()
        io = FakeIO([" ", "d", "q", "k", "1", "q", "n", ">", ">", "<", "q", "q", "w", "q", "q"])
        t = termmod.Terminal(read=io.read, write=io.write)
        spurlos.UI(t, self.game, "anna", "Anna", "en").run()
        out = "".join(io.out)
        self.assertIn("Zum Kabelbruch", out)
        self.assertIn("Black market", out)


class TestTexts(unittest.TestCase):
    def test_same_keys_and_placeholders(self):
        self.assertEqual(set(texts.DE), set(texts.EN))
        for k in texts.DE:
            if isinstance(texts.DE[k], str):
                self.assertEqual(set(re.findall(r"{(\w+)}", texts.DE[k])), set(re.findall(r"{(\w+)}", texts.EN[k])), k)

    def test_every_used_key_exists(self):
        src = (ADDON / "spurlos.py").read_text(encoding="utf-8")
        for key in re.findall(r'self\.t\("(\w+)"[,)]', src):
            self.assertIn(key, texts.DE, key)
        for key in re.findall(r't\("((?:ev|e|rep|news)_)"', src):
            pass
        for k in world.SERVERS:
            self.assertIn("s_" + k, texts.DE)
        for r in world.REGIONS:
            self.assertIn("r_" + r[0], texts.DE)
        for k in balance.TOOLS:
            self.assertIn("t_" + k, texts.DE)
            self.assertIn("td_" + k, texts.DE)
        for k in balance.COMPONENTS:
            self.assertIn("c_" + k, texts.DE)
        for n in ("e_nocredits", "e_noactions", "e_maxlevel", "e_bottleneck", "e_nowear", "e_toomany", "e_gone",
                  "e_hot", "e_noreach", "e_chain", "e_unknown", "e_noplayer", "ev_weak", "ev_notool", "ev_slots",
                  "ev_busy", "ev_locked", "ev_nologs", "ev_nosec", "ev_open", "ev_acted", "ev_alarm", "ev_log",
                  "ev_cut", "ev_busted"):
            self.assertIn(n, texts.DE, n)


class TestWidths(unittest.TestCase):
    def test_footers_and_lines_fit(self):
        for lang in (texts.DE, texts.EN):
            for k, v in lang.items():
                if k.endswith("_keys") or k in ("scene_keys", "press"):
                    self.assertLessEqual(len(v), 78, k)
                if k == "plan_hint":
                    self.assertLessEqual(len(v), 72, k)
            for k in ("bar_text", "data_hint", "data_none", "rumor_note", "day_blackout", "day_audit", "day_sale",
                      "day_rumors", "day_none", "build_fail", "res_busted", "res_logs", "relay_text", "def_text",
                      "def_budget", "market_hint", "team_none", "rep_attacked", "rep_caught", "rep_relay"):
                sample = re.sub(r"{(\w+)}", lambda m: "x" * (16 if m.group(1) in ("who", "region", "name", "server") else 4),
                                lang[k])
                self.assertLessEqual(len(sample), 72, k)
            for line in lang["help"]:
                self.assertLessEqual(len(line), 74, line)


class FakeIO:
    """Gibt Tasten nach und nach aus; sammelt die Ausgabe."""

    def __init__(self, keys):
        self.keys = list(keys)
        self.out = []

    def read(self):
        if not self.keys:
            time.sleep(0.05)
            return b""
        item = self.keys.pop(0)
        if isinstance(item, float):
            time.sleep(item)
            return self.read()
        return item.encode()

    def write(self, data):
        self.out.append(data.decode("utf-8"))


class TestUI(Base):
    def run_ui(self, keys, lang="de", game=None):
        io = FakeIO(keys)
        t = termmod.Terminal(read=io.read, write=io.write)
        ui = spurlos.UI(t, game or self.game, "anna", "Anna", lang)
        ui.run()
        return "".join(io.out)

    def test_menu_screens_both_languages(self):
        for lang in ("de", "en"):
            out = self.run_ui([" ", "w", "q", "a", "q", "n", "q", "l", " ", "h", "q", "c", "q"], lang)
            self.assertIn("SPURLOS", out)

    def test_every_screen_fits_80x24(self):
        for lang in ("de", "en"):
            out = self.run_ui([" ", "w", "t", "q", "q", "a", "q", "d", "q", "k", "1", "q", "n", ">", "<", "7", "\n", "q",
                               "v", "q", "t", "q", "m", "q", "p", "q", "f", "q", "l", "a", "q", "b", "q", "e", " ", "n", "m", " ",
                               "q", "h", "2", "3", "d", " ", "q", "q"], lang)
            for screen in out.split(art.CLEAR):
                lines = screen.split("\r\n")
                self.assertLessEqual(len(lines), 26)
                for line in lines:
                    self.assertLessEqual(termmod.vis(line.replace(art.EOL, "")), 79, line)

    def test_full_hack_through_ui(self):
        self.game.login("anna", "Anna")
        board = self.game.player("anna")["board"]
        self.game.accept("anna", board[0]["id"])
        srv = world.SERVERS[board[0]["server"]]
        order = [s[0] for r in world.REGIONS for s in r[2]]
        num = str(order.index(srv["key"]) + 1)
        # Netz, Server wählen, planen mit 0 Relais, Szene: Passwort, warten, Aktion, warten, Logs, warten, trennen
        keys = [" ", "n", num, "\n", "h", "0", "\n", "p", 6.0, "a", 6.0, "l", 5.0, "x", 0.2, " ", "q", "q", "q"]
        with_low = self.run_ui(keys)
        p = self.game.player("anna")
        if srv["diff"] == 1:
            self.assertEqual(p["done"], 1)
        self.assertIn("SPURLOS", with_low)


class TestMultiUI(Base):
    def setUp(self):
        Base.setUp(self)
        self.game.login("anna", "Anna")

    def drive(self, pid, name, keys, lang="en"):
        io = FakeIO(keys)
        ui = spurlos.UI(termmod.Terminal(read=io.read, write=io.write), self.game, pid, name, lang)
        ui.run()
        return "".join(io.out)

    def test_attack_through_ui_and_report_to_victim(self):
        self.game.login("bert", "Bert")
        with self.game._tx():
            for pid in ("anna", "bert"):
                p = self.game._read(pid)
                p["created"] = "2000-01-01"
                self.game._write(p)
        keys = [" ", "l", "a", "1", "\n", "0", "\n", "p", 3.5, "a", 6.0, "l", 4.0, "x", 0.3, " ", "q", "q"]
        self.drive("anna", "Anna", keys)
        self.assertEqual(self.game.player("bert")["credits"], balance.START_CREDITS - 15)
        self.assertEqual(self.game.player("anna")["credits"], balance.START_CREDITS + 15)
        out = self.drive("bert", "Bert", [" ", " ", "q"], "de")
        self.assertIn("Jemand war in deinem Rechner", out)
        self.assertIn("keine Spur", out)

    def test_mail_team_market_defense_through_ui(self):
        self.game.login("bert", "Bert")
        with self.game._tx():
            p = self.game._read("anna")
            p["credits"] = 1000
            p["data"] = [{"id": 1, "kind": "secret", "server": "stahl", "exp": "2999-01-01"}]
            self.game._write(p)
        keys = [" ", "p", "s", "Bert\n", "Hallo\n", "q",
                "t", "c", "Rostzahn\n", "i", "Bert\n", "q",
                "m", "v", "1\n", "50\n", "q",
                "v", "p", "p", "r", "q", "q"]
        self.drive("anna", "Anna", keys)
        self.assertEqual(self.game.inbox("bert")[0]["text"], "Hallo")
        self.assertEqual(self.game.team_of("anna")["name"], "Rostzahn")
        self.assertEqual(self.game.invites_for("bert")[0]["name"], "Rostzahn")
        self.assertEqual(len(self.game.market_list()), 1)
        self.assertEqual(self.game.player("anna")["relay"], 1)

    def test_epilog_after_season_end_both_results(self):
        for result, word in (("saved", "gerettet"), ("shutdown", "Abschaltung")):
            self.game.force_end(result)
            out = self.drive("anna", "Anna", [" ", " ", " ", "q"], "de")
            self.assertIn(word, out)
            self.assertIsNone(self.game.needs_epilog("anna"))
            self.game.force_restart()
            self.game.login("anna", "Anna")

    def test_frozen_net_message_and_campaign_screen(self):
        self.game.force_end("shutdown")
        out = self.drive("anna", "Anna", [" ", " ", " ", "n", "1", "\n", "h", "q", "q", "b", "q", "q"], "en")
        self.assertIn("Thaw", out)

    def test_everything_renders_in_plain_ascii(self):
        """Im ASCII-Modus (kein ANSI-Zeichensatz) darf nur 7-Bit-Text ausgegeben werden."""
        for lang in ("de", "en"):
            for ansi in (True, False):
                io = FakeIO([" ", "w", "t", "q", "q", "a", "q", "d", "q", "k", "1", "q", "n", "m", " ", ">", "<", "q",
                             "v", "q", "t", "q", "m", "q", "p", "q", "l", "a", "q", "b", "q", "e", " ", "h", "2", "3",
                             "d", " ", "q", "q"])
                t = termmod.Terminal("ascii", ansi, read=io.read, write=io.write)
                spurlos.UI(t, self.game, "anna", "Anna", lang).run()
                raw = b"".join(x.encode("utf-8") for x in io.out)
                raw.decode("ascii")                                  # wirft bei jedem Nicht-ASCII-Zeichen

    def test_all_end_screens_ascii(self):
        for result in ("saved", "shutdown"):
            self.game.force_end(result)
            io = FakeIO([" ", " ", " ", "q"])
            t = termmod.Terminal("ascii", True, read=io.read, write=io.write)
            spurlos.UI(t, self.game, "anna", "Anna", "en").run()
            b"".join(x.encode("utf-8") for x in io.out).decode("ascii")
            self.game.force_restart()
            self.game.login("anna", "Anna")

    def test_small_window_warns(self):
        io = FakeIO([" ", " ", "q"])
        ui = spurlos.UI(termmod.Terminal(read=io.read, write=io.write), self.game, "anna", "Anna", "en", "1", (60, 20))
        ui.run()
        self.assertIn("too small", "".join(io.out))

    def test_delete_account_through_help(self):
        self.game.send_mail("anna", "Anna", "x") if False else None
        io = FakeIO([" ", "h", "x", "NEIN\n", "x", "DELETE\n"])
        ui = spurlos.UI(termmod.Terminal(read=io.read, write=io.write), self.game, "anna", "Anna", "en")
        ui.run()
        self.assertIsNone(self.game._find("anna"))
        self.assertTrue(ui.deleted)
        self.assertIn("No trace", "".join(io.out))

    def test_title_animation_can_be_skipped_and_runs(self):
        out = self.drive("anna", "Anna", [" ", "q"])
        self.assertIn("SPURLOS", out)

    def test_chat_through_ui(self):
        self.drive("anna", "Anna", [" ", "f", "s", "moin zusammen\n", "q", "q"])
        self.assertEqual(self.game.chat_lines()[-1]["text"], "moin zusammen")


class TestInstall(unittest.TestCase):
    def make_instance(self, doors=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "config").mkdir()
        (root / "config" / "bbs.json").write_text("{}")
        if doors is not None:
            (root / "config" / "doors.json").write_text(json.dumps(doors))
        return root

    def test_install_keeps_existing_and_backs_up(self):
        root = self.make_instance([{"key": "G", "name": "X", "command": ["a"]}])
        entry, backup = install.install(root)
        doors = json.loads((root / "config" / "doors.json").read_text())
        self.assertEqual([d["key"] for d in doors], ["G", "S"])
        self.assertTrue(backup.exists())
        self.assertTrue((root / "doors" / "spurlos" / "spurlos.py").exists())
        self.assertTrue((root / "doors" / "spurlos" / "data").is_dir())

    def test_key_taken_and_update_keeps_custom_key(self):
        root = self.make_instance([{"key": "S", "name": "X", "command": ["a"]}])
        with self.assertRaises(ValueError):
            install.install(root)
        install.install(root, key="Z")
        install.install(root)
        doors = json.loads((root / "config" / "doors.json").read_text())
        self.assertEqual(sorted(d["key"] for d in doors), ["S", "Z"])

    def test_uninstall_and_not_an_instance(self):
        root = self.make_instance([])
        install.install(root)
        install.uninstall(root)
        self.assertEqual(json.loads((root / "config" / "doors.json").read_text()), [])
        with self.assertRaises(ValueError):
            install.install(Path(tempfile.gettempdir()) / "gibt-es-nicht")


if __name__ == "__main__":
    unittest.main()
