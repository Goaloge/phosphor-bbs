import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ADDON))

import admin            # noqa: E402
import balance          # noqa: E402
import engine           # noqa: E402
import season           # noqa: E402
import simulate         # noqa: E402
import world            # noqa: E402


class Clock:
    now = 1_800_000_000.0

    def __call__(self):
        return self.now


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.clock = Clock()
        self.rng = random.Random(7)
        self.game = season.Season(Path(self.tmp.name) / "s.db", rng=self.rng, clock=self.clock)
        for pid in ("anna", "bert"):
            self.game.login(pid, pid.capitalize())

    def tearDown(self):
        self.game.close()
        self.tmp.cleanup()

    def set(self, pid, **kw):
        with self.game._tx():
            p = self.game._read(pid)
            p.update(kw)
            self.game._write(p)

    def finish(self, pid, skey, **kw):
        res = {"acted": True, "busted": False, "open_logs": 0, "seconds": 5, "cuts": 0}
        res.update(kw)
        return self.game.end_hack(pid, skey, res, 1)

    def days(self, n):
        self.clock.now += n * 86400


class TestCampaign(Base):
    def test_requirements_and_flow(self):
        with self.assertRaises(engine.GameError) as cm:
            self.game.accept_campaign("anna", "lindwurm")                     # Sparkasse: Ruf fehlt
        self.assertEqual(cm.exception.key, "camprep")
        comps = engine.new_comps()
        comps["net"]["lv"] = 3
        self.set("anna", rep=100, comps=comps, credits=10)
        c = self.game.accept_campaign("anna", "lindwurm")
        self.assertEqual(c["server"], "spark")
        self.assertEqual(c["reward"], int(balance.REWARD[3] * balance.CAMPAIGN_REWARD))
        with self.assertRaises(engine.GameError) as cm:
            self.game.accept_campaign("anna", "halbwert")
        self.assertEqual(cm.exception.key, "campbusy")
        self.game.begin_hack("anna", "spark", [0])
        out = self.finish("anna", "spark")
        self.assertEqual(out["pages"], 1)
        p = self.game.player("anna")
        self.assertEqual(p["campaign"], {"lindwurm": 1})
        self.assertEqual(p["pages"], 1)
        self.assertEqual(self.game.season_info()["pages"], 1)
        self.assertEqual(p["credits"], 10 - balance.HOP_FEE + out["credits"])

    def test_last_step_gives_five_pages_and_campaign_closes(self):
        comps = engine.new_comps()
        comps["net"]["lv"] = 4
        self.set("anna", rep=1000, comps=comps, campaign={"lindwurm": 3})
        c = self.game.accept_campaign("anna", "lindwurm")
        self.assertEqual(c["pages"], 5)
        self.game.begin_hack("anna", "kredit", [])
        self.finish("anna", "kredit")
        with self.assertRaises(engine.GameError) as cm:
            self.game.accept_campaign("anna", "lindwurm")
        self.assertEqual(cm.exception.key, "campdone")

    def test_busted_keeps_step(self):
        comps = engine.new_comps()
        comps["net"]["lv"] = 3
        self.set("anna", rep=100, comps=comps)
        self.game.accept_campaign("anna", "lindwurm")
        self.game.begin_hack("anna", "spark", [])
        self.finish("anna", "spark", busted=True, acted=False)
        self.assertEqual(self.game.player("anna")["campaign"].get("lindwurm", 0), 0)

    def test_all_campaign_servers_exist(self):
        for steps in world.CAMPAIGNS.values():
            for skey, kind in steps:
                self.assertIn(skey, world.SERVERS)
                self.assertIn(kind, engine.KINDS)


class TestSeason(Base):
    def test_ends_by_pages_then_thaw_then_restart(self):
        self.set("anna", rep=400, earned=900, credits=5000, pages=7)
        self.set("bert", rep=100)
        with self.game._tx():
            self.game.db.execute("UPDATE season SET pages=?", (balance.SEASON_GOAL,))
        self.game.check_season()
        info = self.game.season_info()
        self.assertEqual((info["state"], info["result"]), ("ended", "saved"))
        hall = self.game.hall()
        self.assertEqual(hall[0]["rep"], "Anna")
        self.assertEqual(hall[0]["pages"], "Anna")
        with self.assertRaises(engine.GameError) as cm:
            self.game.begin_hack("anna", "kiosk", [])
        self.assertEqual(cm.exception.key, "thaw")
        with self.assertRaises(engine.GameError):
            self.game.begin_attack("anna", "Bert", [])
        self.assertTrue(self.game.needs_epilog("anna"))
        self.game.mark_epilog("anna")
        self.assertIsNone(self.game.needs_epilog("anna"))
        self.days(balance.THAW_DAYS)
        self.game.check_season()
        info = self.game.season_info()
        self.assertEqual((info["no"], info["state"], info["pages"]), (2, "run", 0))
        p = self.game.login("anna", "Anna")
        self.assertEqual(p["credits"], balance.START_CREDITS)
        self.assertEqual(p["rep"], 40)
        self.assertEqual(p["pages"], 0)
        self.assertLessEqual(max(c["lv"] for c in p["comps"].values()), balance.SEASON_KEEP_LEVEL)
        self.assertEqual(self.game.hall()[0]["season"], 1)                  # Ewige Liste bleibt

    def test_ends_by_time(self):
        self.days(balance.SEASON_DAYS)
        self.game.check_season()
        self.assertEqual(self.game.season_info()["result"], "shutdown")

    def test_heirloom_caps_at_three_and_rep_at_fifty(self):
        comps = engine.new_comps()
        comps["cpu"]["lv"] = 9
        self.set("anna", rep=9000, comps=comps)
        self.game.force_end("saved")
        self.game.force_restart()
        p = self.game.player("anna")
        self.assertEqual(p["comps"]["cpu"]["lv"], 3)
        self.assertEqual(p["rep"], 50)

    def test_frost_raises_bill_and_speeds_trace(self):
        self.days(balance.FROST_DAY)
        info = self.game.season_info()
        self.assertTrue(info["frost"])
        self.assertEqual(self.game.bill_factor(), balance.FROST_BILL)
        self.game.login("anna", "Anna")
        p, s, c, extras = self.game.begin_hack("anna", "kiosk", [])
        self.assertAlmostEqual(extras["factor"], balance.FROST_TRACE)

    def test_raid_when_suspicion_high(self):
        self.set("anna", suspicion=95, credits=1000, actions=10)
        self.days(1)
        for seed in range(50):
            self.game.rng = random.Random(seed)
            self.set("anna", suspicion=95, credits=1000, actions=10, day="2000-01-01")
            p = self.game.login("anna", "Anna")
            raids = [r for r in p["report"] if r[0] == "raid"]
            if raids:
                self.assertEqual(p["actions"], 0)
                self.assertEqual(p["credits"], 999 - raids[0][1])
                self.assertGreater(raids[0][1], 150)
                return
        self.fail("nie eine Razzia")

    def test_no_raid_when_calm(self):
        self.set("anna", suspicion=10, credits=1000)
        self.days(1)
        for seed in range(30):
            self.game.rng = random.Random(seed)
            self.set("anna", suspicion=10, credits=1000, day="2000-01-01")
            self.assertNotIn("raid", [r[0] for r in self.game.login("anna", "Anna")["report"]])


class TestAdminAndPrivacy(Base):
    def test_admin_commands(self):
        self.assertIn("Winter 1", admin.run(self.game, ["status"]))
        admin.run(self.game, ["days", "10"])
        self.assertEqual(self.game.season_info()["days"], 10)
        admin.run(self.game, ["end", "saved"])
        self.assertEqual(self.game.season_info()["state"], "ended")
        admin.run(self.game, ["restart"])
        self.assertEqual(self.game.season_info()["no"], 2)
        self.assertIn("Unbekannt", admin.run(self.game, ["unsinn"]))

    def test_export_and_delete_remove_everything(self):
        self.game.send_mail("bert", "Anna", "geheim")
        self.game.say("anna", "hallo")
        self.set("anna", credits=1000)
        self.game.create_team("anna", "Rostzahn")
        dump = json.loads(admin.run(self.game, ["export", "anna"]))
        self.assertEqual(dump["spieler"]["name"], "Anna")
        self.assertEqual(dump["post"][0]["text"], "geheim")
        self.assertIn("gelöscht", admin.run(self.game, ["delete", "anna"]))
        self.assertIsNone(self.game._find("anna"))
        self.assertEqual(self.game.inbox("anna"), [])
        self.assertEqual(self.game.chat_lines(), [])
        self.assertEqual(self.game.team_ranking(), [])
        self.assertIn("Unbekannt", admin.run(self.game, ["delete", "anna"]))


class TestSimulation(unittest.TestCase):
    def test_small_run_keeps_invariants(self):
        stats = simulate.simulate(players=8, days=12, seed=3)
        self.assertGreater(stats["hacks"], 20)
        self.assertGreaterEqual(stats["median_credits"], 0)
        self.assertLess(stats["busted_share"], 0.5)
        self.assertEqual(stats["broke"], 0)

    def test_balance_over_a_season_has_progress_and_risk(self):
        stats = simulate.simulate(players=10, days=40, seed=5)
        self.assertGreater(stats["median_rep"], 100)
        self.assertGreater(stats["top_net"], 2)
        self.assertGreater(stats["busted"], 0)
        self.assertLess(stats["busted_share"], 0.25)


if __name__ == "__main__":
    unittest.main()
