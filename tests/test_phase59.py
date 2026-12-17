"""Zeitgesteuerte Ereignisse."""
import asyncio_quiet  # noqa: F401
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import events


def entry(**kw):
    return {"name": "x", "command": ["{python}", "-c", "print('hallo')"], **kw}


class EventTests(unittest.IsolatedAsyncioTestCase):
    def test_validation(self):
        events.parse(json.dumps([entry(at="04:15", days=[1, 7]), entry(name="y", every=5)]))
        for bad in (entry(), entry(at="4:15"), entry(at="04:15", every=5), entry(every=0), entry(every=True),
                    entry(every=5, days=[0]), entry(every=5, command="rm -rf /"), entry(every=5, timeout=0)):
            with self.assertRaises(ValueError, msg=bad):
                events.parse(json.dumps([bad]))
        with self.assertRaises(ValueError):
            events.parse(json.dumps([entry(every=5), entry(every=6)]))

    def test_due(self):
        ev = events.Events(Path("."), lambda m: None)
        now = time.mktime((2026, 12, 17, 4, 15, 5, 0, 0, -1))          # Donnerstag
        ev.entries = [entry(at="04:15"), entry(name="fr", at="04:15", days=[5]), entry(name="i", every=10)]
        self.assertEqual([e["name"] for e in ev.due(now)], ["x"])
        self.assertEqual(ev.due(now + 20), [])                         # nur einmal am Tag
        self.assertEqual([e["name"] for e in ev.due(now + 601)], ["i"])

    async def test_run_timeout_and_file(self):
        with tempfile.TemporaryDirectory() as d:
            seen = []
            ev = events.Events(Path(d), seen.append)
            self.assertEqual(await ev.run(entry(every=1)), 0)
            self.assertIsNone(await ev.run(entry(every=1, command=["{python}", "-c", "import time; time.sleep(30)"], timeout=1)))
            self.assertIsNone(await ev.run(entry(every=1, command=["/gibt/es/nicht"])))
            self.assertEqual(len(seen), 3)
            (Path(d) / "config").mkdir()
            (Path(d) / "config" / "events.json").write_text("kaputt", encoding="utf-8")
            ev.load()
            self.assertEqual(ev.entries, [])


if __name__ == "__main__":
    unittest.main()
