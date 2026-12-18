"""Rechte und Limits pro Sicherheitsstufe (config/levels.json)."""
import asyncio_quiet  # noqa: F401
import json
import tempfile
import time
import unittest
from pathlib import Path

from phosphor import access, levels
from phosphor.config import Config
from phosphor.gui_admin import Data
from phosphor.server import BBSServer


class CleanTests(unittest.TestCase):
    def test_sorted_and_trimmed(self):
        rows = levels.clean([{"level": 50, "daily_minutes": 240, "name": "Stamm"}, {"level": 10, "daily_minutes": "", "ratio_factor": 2, "x": 1}])
        self.assertEqual(rows, [{"level": 10, "ratio_factor": 2}, {"level": 50, "daily_minutes": 240, "name": "Stamm"}])

    def test_rejects_bad_input(self):
        for bad in ({"level": 300}, {"level": -1}, {"level": "10"}, {"level": 10, "daily_minutes": 5000},
                    {"level": 10, "daily_minutes": "x"}, {"level": 10, "start_menu": "a b"}, {"level": True}):
            with self.assertRaises(ValueError, msg=str(bad)):
                levels.clean([bad])
        with self.assertRaises(ValueError):
            levels.clean([{"level": 10}, {"level": 10}])
        with self.assertRaises(ValueError):
            levels.clean({"level": 10})


class LookupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "config").mkdir()
        self.path = self.base / "config" / "levels.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_highest_level_not_above_the_users_applies(self):
        self.path.write_text(json.dumps([{"level": 10, "daily_minutes": 30}, {"level": 20, "daily_minutes": 120}, {"level": 50, "daily_minutes": 240}]))
        lv = levels.Levels(self.base)
        self.assertEqual([lv.get(n, "daily_minutes") for n in (0, 9, 10, 19, 20, 49, 50, 199)], [None, None, 30, 30, 120, 120, 240, 240])

    def test_missing_value_falls_back_to_the_general_setting(self):
        self.path.write_text(json.dumps([{"level": 20, "daily_minutes": 120}]))
        cfg = Config(daily_minutes=60, daily_download_mb=77)
        cfg.levels = levels.Levels(self.base)
        self.assertEqual(levels.pick(cfg, 20, "daily_minutes"), 120)
        self.assertEqual(levels.pick(cfg, 20, "daily_download_mb"), 77)              # Stufe sagt dazu nichts
        self.assertEqual(levels.pick(cfg, 5, "daily_minutes"), 60)                    # unterhalb aller Zeilen
        self.assertEqual(levels.pick(Config(daily_minutes=60), 20, "daily_minutes"), 60)   # ohne Tabelle

    def test_keys_without_a_general_setting_default_to_unlimited(self):
        self.assertEqual(levels.pick(Config(), 20, "calls_per_day"), 0)
        cfg = Config(); cfg.levels = levels.Levels(self.base)
        self.assertEqual(levels.pick(cfg, 20, "calls_per_day"), 0)

    def test_zero_means_unlimited_and_beats_the_general_value(self):
        self.path.write_text(json.dumps([{"level": 20, "daily_minutes": 0}]))
        cfg = Config(daily_minutes=60); cfg.levels = levels.Levels(self.base)
        self.assertEqual(levels.pick(cfg, 20, "daily_minutes"), 0)

    def test_broken_file_is_ignored_and_reported(self):
        self.path.write_text("{kaputt")
        lv = levels.Levels(self.base)
        self.assertIsNone(lv.get(20, "daily_minutes"))
        self.assertTrue(lv.error)

    def test_changes_are_picked_up(self):
        lv = levels.Levels(self.base)
        self.assertIsNone(lv.get(20, "daily_minutes"))
        self.path.write_text(json.dumps([{"level": 20, "daily_minutes": 9}]))
        lv._checked = float("-inf")
        self.assertEqual(lv.get(20, "daily_minutes"), 9)


class AppliedTests(unittest.TestCase):
    """Die Stufen-Werte kommen bei Download-Limit, Ratio und Anrufen wirklich an."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        cfg = Config(host="127.0.0.1", port=0, daily_download_mb=10, ratio_factor=1, ratio_start_mb=5)
        cfg.save(self.base / "config" / "bbs.json")
        (self.base / "config" / "levels.json").write_text(json.dumps(
            [{"level": 10, "daily_download_mb": 20, "ratio_factor": 2, "ratio_start_mb": 8}, {"level": 30, "daily_download_mb": 0}]))
        self.server = BBSServer(self.base, cfg)
        self.db = self.server.db
        self.a = self.db.create_user("anna", "h", level=10)
        self.b = self.db.create_user("bert", "h", level=40)
        self.c = self.db.create_user("carl", "h", level=5)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_download_limit_by_level(self):
        mb = 1048576
        self.assertEqual(self.server.download_remaining(self.db.get_user(self.a)), 20 * mb)
        self.assertIsNone(self.server.download_remaining(self.db.get_user(self.b)))            # 0 = unbegrenzt
        self.assertEqual(self.server.download_remaining(self.db.get_user(self.c)), 10 * mb)   # unterhalb: allgemein

    def test_ratio_by_level(self):
        cfg = self.server.config
        self.assertEqual(access.factor_for(cfg, self.db, self.db.get_user(self.a)), 2)
        self.assertEqual(access.factor_for(cfg, self.db, self.db.get_user(self.c)), 1)
        self.assertEqual(access.balance(cfg, self.db, self.a), 8 * 1048576)
        self.assertEqual(access.balance(cfg, self.db, self.c), 5 * 1048576)

    def test_user_value_still_wins(self):
        self.db.update_user(self.a, dl_limit_mb=3)
        self.assertEqual(self.server.download_remaining(self.db.get_user(self.a)), 3 * 1048576)

    def test_calls_today(self):
        now = time.time()
        self.assertEqual(self.db.calls_today(self.a), 0)
        self.db.log_call(self.a, "127.0.0.1"); self.db.log_call(self.a, "127.0.0.1"); self.db.log_call(self.b, "127.0.0.1")
        self.assertEqual(self.db.calls_today(self.a), 2)
        self.assertEqual(self.db.calls_today(self.a, now + 2 * 86400), 0)

    def test_panel_api_roundtrip(self):
        d = Data(self.base)
        got = d.levels()
        self.assertEqual(len(got["rows"]), 2)
        self.assertEqual(got["defaults"]["daily_download_mb"], 10)
        d.levels_save(rows=[{"level": 15, "daily_minutes": 45, "calls_per_day": 3}])
        self.assertEqual(d.levels()["rows"], [{"level": 15, "daily_minutes": 45, "calls_per_day": 3}])
        with self.assertRaises(ValueError):
            d.levels_save(rows=[{"level": 15, "daily_minutes": 99999}])
        self.assertEqual(d.levels()["rows"][0]["daily_minutes"], 45)                          # Fehler ändert nichts
        d.levels_save(rows=[])
        self.assertFalse((self.base / "config" / "levels.json").exists())


class LoginTests(unittest.IsolatedAsyncioTestCase):
    """Echte Anmeldungen: Anrufe pro Tag nach Stufe, Zeit nach Stufe."""

    async def asyncSetUp(self):
        import asyncio
        from phosphor import auth
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "config").mkdir()
        (self.base / "config" / "levels.json").write_text(json.dumps([{"level": 10, "calls_per_day": 2, "daily_minutes": 45}]))
        self.server = BBSServer(self.base, Config(host="127.0.0.1", port=0))
        await self.server.start()
        self.db = self.server.db
        h = auth.hash_password("password1")
        self.anna = self.db.create_user("anna", h, level=10)
        self.boss = self.db.create_user("boss", h, level=255)

    async def asyncTearDown(self):
        await self.server.stop()
        self.db.close()
        self.tmp.cleanup()

    async def call(self, handle, expect):
        import asyncio
        from test_phosphor import Client
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        await c.expect("Language"); c.send("E")
        await c.expect("Choose"); c.send("3")
        await c.expect("Handle"); c.send(handle + "\r\0")
        await c.expect("Password"); c.send("password1" + "\r\0")
        await c.expect(expect)
        w.close()

    async def test_third_call_of_the_day_is_refused(self):
        await self.call("anna", "press any key")
        await self.call("anna", "press any key")
        await self.call("anna", "already called 2 time")
        self.assertEqual(self.db.calls_today(self.anna), 2)                      # der abgewiesene zählt nicht

    async def test_sysop_is_exempt(self):
        for _ in range(3):
            await self.call("boss", "press any key")

    async def test_time_left_follows_the_level(self):
        sessions = []
        import asyncio
        from test_phosphor import Client
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        await c.expect("Language"); c.send("E")
        await c.expect("Choose"); c.send("3")
        await c.expect("Handle"); c.send("anna\r\0")
        await c.expect("Password"); c.send("password1\r\0")
        await c.expect("press any key")
        s = next(iter(self.server.nodes.values()))
        self.assertLessEqual(s.time_left(), 45 * 60)
        self.assertGreater(s.time_left(), 44 * 60)
        w.close()


if __name__ == "__main__":
    unittest.main()
