"""Übersicht: Countdown bis zum nächsten Netzabruf."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import json
import tempfile
import unittest
from pathlib import Path

from phosphor import control, gui_stats


class ScheduleTests(unittest.TestCase):
    def test_remaining_seconds_per_uplink(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "config").mkdir()
            (base / "config" / "ftn.json").write_text(json.dumps({"enabled": True, "address": "21:1/2", "links": [
                {"name": "hub", "address": "21:1/1", "host": "h", "poll_minutes": 30},
                {"name": "hand", "address": "21:1/3", "host": "h"}]}), encoding="utf-8")
            control.remember_next(base, "21:1/1", 1000.0 + 90)
            hub, hand = gui_stats.schedule(base, now=1000.0)
            self.assertEqual((hub["due_in"], hand["due_in"], hand["poll_minutes"]), (90, None, 0))
            self.assertEqual(gui_stats.schedule(base, now=5000.0)[0]["due_in"], 0)


if __name__ == "__main__":
    unittest.main()
