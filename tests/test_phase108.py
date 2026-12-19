"""Ereignisse (0.60.0): eingebaute Aktionen, letzter Lauf, „Jetzt ausführen“ aus der Oberfläche."""
import asyncio_quiet  # noqa: F401
import asyncio
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import control, events, maintenance
from phosphor.config import Config
from phosphor.server import BBSServer


class ParseTests(unittest.TestCase):
    def test_exactly_one_of_command_and_action(self):
        self.assertEqual(events.problem({"name": "a", "action": "backup", "at": "04:00"}), "")
        self.assertIn("genau eines", events.problem({"name": "a", "at": "04:00"}))
        self.assertIn("genau eines", events.problem({"name": "a", "action": "backup", "command": ["x"], "at": "04:00"}))
        self.assertIn("action muss", events.problem({"name": "a", "action": "shell", "at": "04:00"}))


class NextRunTests(unittest.TestCase):
    def test_next_run_for_time_interval_and_disabled(self):
        ev = events.Events(Path("."), lambda _: None)
        now = time.mktime((2026, 12, 19, 12, 0, 30, 0, 0, -1))           # Samstag
        at = lambda *a: time.mktime(a + (0, 0, -1))
        self.assertEqual(ev.next_run({"name": "a", "at": "12:00"}, now), at(2026, 12, 19, 12, 0, 0))
        self.assertEqual(ev.next_run({"name": "a", "at": "04:00"}, now), at(2026, 12, 20, 4, 0, 0))
        self.assertEqual(ev.next_run({"name": "a", "at": "04:00", "days": [1]}, now), at(2026, 12, 21, 4, 0, 0))
        ev.last["b"] = now - 600
        self.assertEqual(ev.next_run({"name": "b", "every": 30}, now), now + 1200)
        self.assertEqual(ev.next_run({"name": "b", "every": 30, "days": [7]}, now), at(2026, 12, 20, 0, 0, 0))
        self.assertIsNone(ev.next_run({"name": "a", "at": "04:00", "enabled": False}, now))


class SignalTests(unittest.TestCase):
    def test_expressions(self):
        test, wanted = events.expression("(mail.in|mail.new)!busy")
        self.assertEqual(wanted, {"mail.in", "mail.new"})
        self.assertTrue(test({"mail.in"}))
        self.assertFalse(test({"mail.in", "busy"}))
        self.assertFalse(test(set()))
        for bad in ("!a", "a|!b", "../x", "a|", "(a", "a b", ""):
            with self.assertRaises(ValueError, msg=bad):
                events.expression(bad)

    def test_a_signal_fires_once_and_is_consumed(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "config").mkdir()
            (base / "config" / "events.json").write_text(json.dumps(
                [{"name": "a", "action": "poll", "semaphore": "message.new"},
                 {"name": "b", "action": "cleanup", "semaphore": "message.new"}]))
            ev = events.Events(base, lambda _: None)
            ev.load()
            self.assertFalse(events.signal_if_wanted(base, "upload.new"))        # niemand wartet darauf
            self.assertTrue(events.signal_if_wanted(base, "message.new"))
            self.assertEqual([e["name"] for e in ev.due(1000.0)], ["a", "b"])
            self.assertEqual(ev.due(1020.0), [])
            self.assertIsNone(ev.next_run(ev.entries[0], 1000.0))


class MoreScheduleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "config").mkdir()
        self.now = time.mktime((2026, 12, 19, 12, 15, 10, 0, 0, -1))

    def tearDown(self):
        self.tmp.cleanup()

    def events(self, *entries):
        (self.base / "config" / "events.json").write_text(json.dumps(list(entries)))
        ev = events.Events(self.base, lambda _: None)
        ev.load()
        return ev

    def test_hourly(self):
        ev = self.events({"name": "h", "action": "cleanup", "hourly": 15})
        self.assertEqual(len(ev.due(self.now)), 1)
        self.assertEqual(ev.due(self.now + 20), [])
        self.assertEqual(ev.next_run(ev.entries[0], self.now), self.now - 10 + 3600)
        self.assertEqual(len(ev.due(self.now + 3600)), 1)

    def test_a_missed_run_is_caught_up_once_and_only_on_request(self):
        ev = self.events({"name": "a", "action": "cleanup", "at": "04:00", "catch_up": True},
                         {"name": "b", "action": "cleanup", "at": "04:00"})
        old = {"time": int(self.now - 2 * 86400), "status": "ok", "text": ""}
        events.state_file(self.base).parent.mkdir(parents=True)
        events.state_file(self.base).write_text(json.dumps({"a": old, "b": old}))
        self.assertEqual([e["name"] for e in ev.due(self.now)], ["a"])
        self.assertEqual(ev.due(self.now + 20), [])

    def test_new_actions_need_their_fields(self):
        self.assertIn("address", events.problem({"name": "a", "action": "areafix", "at": "04:00"}))
        self.assertIn("text", events.problem({"name": "a", "action": "notice", "at": "04:00"}))
        self.assertIn("warn", events.problem({"name": "a", "action": "logoff", "at": "04:00", "warn": 90}))
        self.assertIn("command", events.problem({"name": "a", "command": [["x"], []], "at": "04:00"}))


class RunTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "config").mkdir()
        self.server = BBSServer(self.base, Config(host="127.0.0.1", port=0, sysop_name="sysop"))
        await self.server.start()
        self.server.scheduler.events = events.Events(self.base, self.server.audit,
                                                     lambda e: maintenance.run_action(self.server, e))

    async def asyncTearDown(self):
        await self.server.stop()
        self.server.db.close()
        self.tmp.cleanup()

    def write(self, *entries):
        (self.base / "config" / "events.json").write_text(json.dumps(list(entries)))

    async def finish(self):
        ev = self.server.scheduler.events
        while ev.running:
            await asyncio.gather(*list(ev.running.values()))

    async def test_a_built_in_action_runs_and_its_result_is_kept(self):
        self.write({"name": "Aufräumen", "action": "cleanup", "at": "04:00"})
        self.assertTrue(self.server.scheduler.events.run_now("Aufräumen"))
        await self.finish()
        state = events.read_state(self.base)["Aufräumen"]
        self.assertEqual(state["status"], "ok")
        self.assertIn("cleanup:", state["text"])

    async def test_a_failing_action_and_program_are_reported(self):
        self.write({"name": "Anruf", "action": "poll", "every": 60},
                   {"name": "Kaputt", "command": [sys.executable, "-c", "raise SystemExit(3)"], "every": 60})
        ev = self.server.scheduler.events
        self.assertTrue(ev.run_now("Anruf"))
        self.assertTrue(ev.run_now("Kaputt"))
        self.assertFalse(ev.run_now("gibt es nicht"))
        await self.finish()
        state = events.read_state(self.base)
        self.assertEqual(state["Anruf"]["status"], "failed")
        self.assertIn("keine Gegenstelle", state["Anruf"]["text"])
        self.assertEqual(state["Kaputt"]["status"], "failed")
        self.assertIn("3", state["Kaputt"]["text"])

    async def test_the_running_bbs_publishes_the_next_run(self):
        self.write({"name": "Takt", "action": "cleanup", "every": 30})
        self.server.scheduler.events.tick(1000000.0)
        self.assertEqual(events.read_next(self.base), {"Takt": 1001800})

    async def test_the_bbs_sets_its_own_signals(self):
        self.write({"name": "Sofort", "action": "cleanup", "semaphore": "upload.new"})
        await self.server.plugins.emit("file_uploaded", session=None, file_id=1, name="x", status="ok")
        self.assertTrue((events.semaphore_dir(self.base) / "upload.new").exists())
        self.server.scheduler.events.tick(1000.0)
        await self.finish()
        self.assertEqual(events.read_state(self.base)["Sofort"]["status"], "ok")
        self.assertFalse((events.semaphore_dir(self.base) / "upload.new").exists())

    async def test_commands_run_in_order_and_stop_at_the_first_failure(self):
        mark = lambda n, code: [sys.executable, "-c", "open('%s','w'); raise SystemExit(%d)" % (n, code)]
        self.write({"name": "Kette", "command": [mark("eins", 0), mark("zwei", 1), mark("drei", 0)], "every": 60})
        self.server.scheduler.events.run_now("Kette")
        await self.finish()
        self.assertTrue((self.base / "zwei").exists())
        self.assertFalse((self.base / "drei").exists())
        self.assertEqual(events.read_state(self.base)["Kette"]["status"], "failed")

    async def test_notice_and_logoff(self):
        class Fake:
            def __init__(self, level):
                self.user, self.level, self.notices = {"id": level}, level, []
        caller, sysop = Fake(10), Fake(255)
        gone = []

        async def disconnect(sess, key):
            gone.append(sess)
        nodes, original = self.server.nodes, self.server._disconnect
        self.server.nodes, self.server._disconnect = {1: caller, 2: sysop}, disconnect
        try:
            self.assertIn("2", await maintenance.run_action(self.server, {"action": "notice", "text": "Wartung"}))
            self.assertEqual(caller.notices, ["Wartung"])
            await maintenance.run_action(self.server, {"action": "logoff", "warn": 0})
            self.assertEqual(gone, [caller])
        finally:
            self.server.nodes, self.server._disconnect = nodes, original

    async def test_run_now_request_from_the_panel(self):
        self.write({"name": "Aufräumen", "action": "cleanup", "at": "04:00", "enabled": False})
        self.server.control.publish()
        control.request_event(self.base, "Aufräumen")
        self.assertEqual(control.process_events(self.server), 1)
        await self.finish()
        self.assertEqual(events.read_state(self.base)["Aufräumen"]["status"], "ok")


if __name__ == "__main__":
    unittest.main()
