import random
import sys
import tempfile
import unittest
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ADDON))

import balance          # noqa: E402
import engine           # noqa: E402
import scene as scenemod  # noqa: E402
import social           # noqa: E402
import world            # noqa: E402


class Clock:
    now = 1_800_000_000.0

    def __call__(self):
        return self.now


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.clock = Clock()
        self.game = social.Social(Path(self.tmp.name) / "s.db", rng=random.Random(5), clock=self.clock)
        for pid, name in (("anna", "Anna"), ("bert", "Bert"), ("cleo", "Cleo")):
            self.game.login(pid, name)
        self.age(5)

    def tearDown(self):
        self.game.close()
        self.tmp.cleanup()

    def age(self, days):
        """Alle Spieler sind schon älter (Neulingsschutz vorbei)."""
        with self.game._tx():
            for pid in ("anna", "bert", "cleo"):
                p = self.game._read(pid)
                p["created"] = "2000-01-01"
                self.game._write(p)

    def set(self, pid, **kw):
        with self.game._tx():
            p = self.game._read(pid)
            p.update(kw)
            self.game._write(p)


class TestMail(Base):
    def test_send_read_delete_and_limits(self):
        self.game.send_mail("anna", "bert", "Hallo \x1b[2J Bert")
        self.assertEqual(self.game.unread("bert"), 1)
        mail = self.game.inbox("bert")[0]
        self.assertNotIn("\x1b", mail["text"])
        self.assertEqual(mail["from_name"], "Anna")
        self.game.mark_read("bert", mail["id"])
        self.assertEqual(self.game.unread("bert"), 0)
        self.game.delete_mail("anna", mail["id"])                 # fremde Post ist unantastbar
        self.assertEqual(len(self.game.inbox("bert")), 1)
        self.game.delete_mail("bert", mail["id"])
        self.assertEqual(self.game.inbox("bert"), [])
        with self.assertRaises(engine.GameError):
            self.game.send_mail("anna", "anna", "x")
        with self.assertRaises(engine.GameError):
            self.game.send_mail("anna", "niemand", "x")
        for _ in range(balance.MAIL_PER_HOUR):
            self.game.send_mail("anna", "bert", "x")
        with self.assertRaises(engine.GameError) as cm:
            self.game.send_mail("anna", "bert", "x")
        self.assertEqual(cm.exception.key, "rate")

    def test_mail_length_cut(self):
        self.game.send_mail("anna", "bert", "a" * 500)
        self.assertEqual(len(self.game.inbox("bert")[0]["text"]), balance.MAIL_LEN)


class TestChat(Base):
    def test_chat_and_rate_limit(self):
        self.game.say("anna", "moin")
        self.assertEqual(self.game.chat_lines()[-1]["text"], "moin")
        for _ in range(balance.CHAT_PER_MIN - 1):
            self.game.say("anna", "x")
        with self.assertRaises(engine.GameError):
            self.game.say("anna", "x")
        self.clock.now += 61
        self.game.say("anna", "wieder")


class TestDefense(Base):
    def test_budget_and_levels(self):
        self.assertEqual(self.game.set_defense("anna", {"pass": 2}), {"pass": 2})
        with self.assertRaises(engine.GameError) as cm:
            self.game.set_defense("anna", {"pass": 2, "fire": 2, "mon": 1})
        self.assertEqual(cm.exception.key, "budget")
        with self.assertRaises(engine.GameError) as cm:
            self.game.set_defense("anna", {"pass": 5})
        self.assertEqual(cm.exception.key, "toohigh")
        self.assertEqual(self.game.set_defense("anna", {"fire": 1}), {"fire": 1, "pass": 1})


class TestAttack(Base):
    def run_attack(self, att="anna", target="Bert", acted=True, busted=False, logs=0):
        self.game.begin_attack(att, target, [])
        tid = self.game._find(target)["id"]
        return self.game.end_attack(att, tid, {"acted": acted, "busted": busted, "open_logs": logs, "seconds": 9,
                                                "cuts": 0}, 0)

    def test_attack_takes_at_most_ten_percent_and_reports_anonymously(self):
        self.set("bert", credits=1000)
        out = self.run_attack()
        self.assertEqual(out["credits"], 100)
        self.assertEqual(self.game.player("bert")["credits"], 900)
        rep = self.game.take_report("bert")
        self.assertIn(["attacked", 100, ""], rep)                  # Logs gelöscht: keine Spur

    def test_open_logs_reveal_the_attacker(self):
        self.set("bert", credits=1000)
        self.run_attack(logs=1)
        self.assertIn(["attacked", 100, "Anna"], self.game.take_report("bert"))

    def test_loot_is_capped_by_level(self):
        self.set("bert", credits=10**6)
        self.assertEqual(self.run_attack()["credits"], balance.ATTACK_CAP_PER_LEVEL * 1)

    def test_busted_attacker_pays_and_target_is_told(self):
        self.set("bert", credits=500)
        self.set("anna", credits=400)
        out = self.run_attack(busted=True, acted=False)
        self.assertGreater(out["fine"], 0)
        self.assertEqual(self.game.player("bert")["credits"], 500 + out["fine"] // 2)
        self.assertTrue(any(r[0] == "caught" and r[1] == "Anna" for r in self.game.take_report("bert")))

    def test_newbie_protection_and_self_and_team(self):
        with self.game._tx():
            p = self.game._read("bert")
            p["created"] = self.game._today()
            self.game._write(p)
        with self.assertRaises(engine.GameError) as cm:
            self.game.begin_attack("anna", "Bert", [])
        self.assertEqual(cm.exception.key, "protected")
        with self.assertRaises(engine.GameError) as cm:
            self.game.begin_attack("anna", "Anna", [])
        self.assertEqual(cm.exception.key, "self")
        self.set("anna", credits=1000)
        self.game.create_team("anna", "Rostzahn")
        self.set("cleo", rep=0)
        self.game.invite("anna", "Cleo")
        self.game.join("cleo", self.game.invites_for("cleo")[0]["id"])
        with self.assertRaises(engine.GameError) as cm:
            self.game.begin_attack("anna", "Cleo", [])
        self.assertEqual(cm.exception.key, "teammate")

    def test_daily_limits(self):
        for _ in range(balance.ATTACKS_PER_TARGET):
            self.game.begin_attack("anna", "Bert", [])
        with self.assertRaises(engine.GameError) as cm:
            self.game.begin_attack("anna", "Bert", [])
        self.assertEqual(cm.exception.key, "limit_target")
        self.clock.now += 86400
        self.game.begin_attack("anna", "Bert", [])

    def test_no_rep_for_bullying_the_weak(self):
        self.set("anna", rep=300)
        self.set("bert", credits=500, rep=10)
        out = self.run_attack()
        self.assertEqual(out["rep"], 0)

    def test_attack_scene_uses_stored_defense(self):
        self.set("bert", defense={"pass": 2, "fire": 1})
        _, server, sec, tid, extras = self.game.begin_attack("anna", "Bert", [])
        self.assertEqual(sec, {"pass": 2, "fire": 1})
        self.assertEqual(server["diff"], 2)
        sc = scenemod.Scene(server, "steal", {"pass": 2, "fire": 1, "logs": 1}, engine.new_comps(), 0, 0, False, 0.0,
                            sec=sec)
        self.assertEqual(set(sc.sec), {"pass", "fire"})

    def test_relay_owner_gets_paid_and_log_report(self):
        self.game.set_relay("cleo", True)
        self.set("anna", credits=100)
        p, s, c, extras = self.game.begin_hack("anna", "kiosk", [0])
        self.assertEqual(extras["relays"], ["Cleo"])
        before = self.game.player("cleo")["credits"]
        self.game.end_hack("anna", "kiosk", {"acted": True, "busted": False, "open_logs": 1, "seconds": 5, "cuts": 0}, 1)
        self.assertEqual(self.game.player("cleo")["credits"], before)   # Zahlung kam schon beim Start
        self.assertIn(["relay", "kiosk", "Anna"], self.game.take_report("cleo"))


class TestTeam(Base):
    def test_create_invite_join_cash_leave(self):
        self.set("anna", credits=500)
        self.game.create_team("anna", "Rostzahn")
        self.assertEqual(self.game.player("anna")["credits"], 300)
        with self.assertRaises(engine.GameError):
            self.game.create_team("bert", "x")
        self.game.invite("anna", "Bert")
        with self.assertRaises(engine.GameError):
            self.game.invite("bert", "Cleo")                         # nur der Gründer lädt ein
        self.game.join("bert", self.game.invites_for("bert")[0]["id"])
        info = self.game.team_of("bert")
        self.assertEqual({m["name"] for m in info["members"]}, {"Anna", "Bert"})
        self.game.team_cash("bert", 50)
        with self.assertRaises(engine.GameError):
            self.game.team_cash("bert", -10)                         # nur der Gründer hebt ab
        self.game.team_cash("anna", -30)
        self.assertEqual(self.game.team_of("anna")["cash"], 20)
        self.game.leave_team("anna")
        self.assertEqual(self.game.team_of("bert")["founder"], "bert")
        self.game.leave_team("bert")
        self.assertEqual(self.game.team_ranking(), [])

    def test_team_limit_and_unique_name(self):
        self.set("anna", credits=1000)
        self.set("bert", credits=1000)
        self.game.create_team("anna", "Rostzahn")
        with self.assertRaises(engine.GameError) as cm:
            self.game.create_team("bert", "Rostzahn")
        self.assertEqual(cm.exception.key, "nameused")


class TestMarket(Base):
    def test_offer_buy_cancel_expire(self):
        item = {"id": 1, "kind": "secret", "server": "stahl", "exp": "2999-01-01"}
        self.set("anna", data=[item], next_id=2)
        self.set("bert", credits=500)
        self.game.offer("anna", 1, 100)
        self.assertEqual(self.game.player("anna")["data"], [])
        offers = self.game.market_list()
        self.assertEqual(len(offers), 1)
        with self.assertRaises(engine.GameError):
            self.game.buy_offer("anna", offers[0]["id"])             # nicht vom eigenen Angebot
        before = self.game.player("anna")["credits"]
        self.game.buy_offer("bert", offers[0]["id"])
        self.assertEqual(self.game.player("anna")["credits"], before + 95)
        self.assertEqual(self.game.player("bert")["credits"], 400)
        self.assertEqual(len(self.game.player("bert")["data"]), 1)
        with self.assertRaises(engine.GameError):
            self.game.buy_offer("bert", offers[0]["id"])             # schon weg
        # Rückgabe nach Ablauf
        self.set("anna", data=[item], next_id=3)
        self.game.offer("anna", 1, 100)
        self.clock.now += 5 * 86400
        self.assertEqual(self.game.market_list(), [])
        self.assertEqual(len(self.game.player("anna")["data"]), 1)

    def test_cancel_and_limits(self):
        items = [{"id": i, "kind": "secret", "server": "stahl", "exp": "2999-01-01"} for i in range(1, 13)]
        self.set("anna", data=items, next_id=20)
        self.set("anna", comps=dict(engine.new_comps(), disk={"lv": 10, "cond": 100}))
        for i in range(1, balance.MARKET_MAX + 1):
            self.game.offer("anna", i, 10)
        with self.assertRaises(engine.GameError) as cm:
            self.game.offer("anna", 11, 10)
        self.assertEqual(cm.exception.key, "marketfull")
        offers = self.game.market_list()
        self.game.cancel_offer("anna", offers[0]["id"])
        with self.assertRaises(engine.GameError):
            self.game.cancel_offer("bert", offers[1]["id"])
        with self.assertRaises(engine.GameError):
            self.game.offer("anna", 11, 0)


class TestReportAccumulates(Base):
    def test_new_day_keeps_waiting_reports(self):
        self.set("bert", credits=1000)
        self.game.begin_attack("anna", "Bert", [])
        self.game.end_attack("anna", self.game._find("Bert")["id"],
                             {"acted": True, "busted": False, "open_logs": 0, "seconds": 1, "cuts": 0}, 0)
        self.clock.now += 86400
        self.game.login("bert", "Bert")
        kinds = [r[0] for r in self.game.take_report("bert")]
        self.assertIn("attacked", kinds)


if __name__ == "__main__":
    unittest.main()
