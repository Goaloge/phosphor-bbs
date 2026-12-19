"""0.68.0: Statistik-Befehle für Anrufer."""
import asyncio_quiet  # noqa: F401
import asyncio
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from test_phase5a import Base, ENTER
from test_phase24 import raw_until
from test_phosphor import Client

COMMANDS = [("A", "usage", "last 30 days"), ("B", "daystats:3", "The last 3 days"), ("C", "msgstats", "Message volume"),
            ("D", "sysinfo", "System information"), ("E", "levels", "Mitglied"), ("F", "yearstats", "Calls 20"),
            ("G", "lastuploads:5", "Nothing yet"), ("H", "toplists:schnitt", "Messages per call"), ("I", "toplists:downloads", "Most downloads")]


class StatsTests(Base):
    async def test_every_statistics_command_runs(self):
        (self.server.base_dir / "config").mkdir(exist_ok=True)
        (self.server.base_dir / "config" / "levels.json").write_text(json.dumps([{"level": 10, "name": "Mitglied", "daily_minutes": 60}]))
        area = self.db.create_area("st", "Statistik")
        self.db.post_message(area, self.alice, "s", "b")
        folder = self.server.base_dir / "themes" / self.server.config.theme
        folder.mkdir(parents=True, exist_ok=True)
        items = [{"key": k, "text": "menu.main.logout", "action": a} for k, a, _ in COMMANDS] + [
            {"key": "Q", "text": "menu.main.logout", "action": "logout"}]
        (folder / "menus.json").write_text(json.dumps({"main": {"title": "menu.main.title", "items": items}}))
        self.server.theme = self.server.theme.reload()
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        for expect, reply in (("Language", "E"), ("Choose", "1"), ("Handle", "alice" + ENTER), ("Password", "password1" + ENTER),
                              ("press any key", " ")):
            await c.expect(expect)
            c.send(reply)
        await c.expect("Main Menu")
        for key, action, seen in COMMANDS:
            c.send(key)
            await raw_until(c, seen)
            for _ in range(2 if action == "yearstats" else 1):
                await raw_until(c, "press any key") if _ else None
                c.send(" ")
            await raw_until(c, "Main Menu")
        w.close()


if __name__ == "__main__":
    unittest.main()
