# Aufstieg durch Nutzung, Rangtabelle und Startgruppen.
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import test_phase2
from phosphor import levels, promote


class PromotionTests(test_phase2.Phase2Tests):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        base = Path(self.tmp.name)
        (base / "config").mkdir(exist_ok=True)
        (base / "config" / "levels.json").write_text(json.dumps([
            {"level": 20, "name": "Member", "need_calls": 1, "daily_minutes": 120, "group": "vips"},
            {"level": 90, "name": "Chief", "need_calls": 1},
            {"level": 255, "name": "Admin", "need_calls": 1}]), encoding="utf-8")
        cfg = self.server.config
        cfg.levels = levels.Levels(base)
        cfg.promote_enabled, cfg.promote_max = True, 50
        self.db.conn.execute("INSERT INTO bbs_groups (name) VALUES ('vips')")

    async def test_login_promotes_up_to_the_limit_and_tells_the_user(self):
        c = await self.login("alice", before="You are now")
        u = self.db.get_user(self.alice)
        self.assertEqual(u["level"], 20)                       # nicht 90 (über der Grenze) und nie 255
        self.assertEqual([g["name"] for g in self.db.user_groups(self.alice)], ["vips"])
        self.assertEqual([m["subject"] for m in self.db.inbox(self.alice)], ["You have been promoted: Member"])
        self.assertIn("Minutes per day: 120", self.db.get_mail(self.db.inbox(self.alice)[0]["id"], self.alice)["body"])

    async def test_limit_can_never_reach_sysop(self):
        self.server.config.promote_max = 255
        have = {"calls": 5, "posts": 0, "uploads": 0, "points": 0, "days": 0}
        self.assertEqual(promote.reachable(self.server.config, 10, have)["level"], 90)
        self.assertIsNone(promote.reachable(self.server.config, 90, have))

    async def test_switched_off_means_no_promotion(self):
        self.server.config.promote_enabled = False
        c = await self.login("bob")
        await self.to_main(c)
        self.assertEqual(self.db.get_user(self.bob)["level"], 10)

    async def test_points_count_once_a_day_and_respect_the_daily_limit(self):
        from phosphor import points
        cfg = self.server.config
        cfg.points_enabled, cfg.points_call, cfg.points_post, cfg.points_daily_max = True, 5, 10, 22
        cfg.promote_enabled = False
        c = await self.login("bob")
        await self.to_main(c)
        self.assertEqual(self.db.get_user(self.bob)["points"], 5)                  # der Anruf
        self.assertEqual(points.award(self.server, self.bob, "call"), 0)           # nur einmal am Tag
        self.assertEqual(points.award(self.server, self.bob, "post"), 10)
        self.assertEqual(points.award(self.server, self.bob, "post"), 7)           # Tagesgrenze 22
        self.assertEqual(self.db.get_user(self.bob)["points"], 22)

    async def test_downloads_and_time_give_points(self):
        from phosphor import access, points
        cfg = self.server.config
        cfg.points_enabled, cfg.points_download, cfg.points_time, cfg.points_daily_max = True, 2, 1, 0
        access.charge_download(cfg, self.db, self.db.get_user(self.bob), [{"size": 1}, {"size": 2}])
        self.assertEqual(self.db.get_user(self.bob)["points"], 4)
        self.assertEqual(points.award(self.server, self.bob, "time", 1800 // points.TIME_STEP), 3)


for _name in dir(test_phase2.Phase2Tests):                      # die geerbten Tests laufen in ihrer eigenen Datei
    if _name.startswith("test_") and _name not in PromotionTests.__dict__:
        setattr(PromotionTests, _name, None)

if __name__ == "__main__":
    unittest.main()
