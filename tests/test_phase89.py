"""Betrieb (0.41.0): Protokoll-Einstellungen, BinkP-Zeitgrenzen, Erreichbarkeit der Ports, Ort der BBS."""
import asyncio_quiet  # noqa: F401
import asyncio
import logging
import logging.handlers
import socket
import tempfile
import unittest
from pathlib import Path

from phosphor import binkp, gui, gui_overview
from phosphor.config import Config
from phosphor.server import BBSServer, setup_logging


class LoggingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = logging.getLogger("phosphor")
        self.audit = logging.getLogger("phosphor.audit")
        self.saved = (self.root.handlers[:], self.root.level, self.audit.handlers[:])
        self.root.handlers.clear(); self.audit.handlers.clear()

    def tearDown(self):
        for h in self.root.handlers + self.audit.handlers:
            h.close()
        self.root.handlers[:], self.root.level, self.audit.handlers[:] = self.saved[0], self.saved[1], self.saved[2]
        self.tmp.cleanup()

    def files(self):
        return [h for h in self.root.handlers if isinstance(h, logging.handlers.RotatingFileHandler)]

    def test_settings_are_used(self):
        setup_logging(Path(self.tmp.name), Config(log_level="debug", log_max_kb=250, log_keep=2))
        self.assertEqual(self.root.level, logging.DEBUG)
        h = self.files()[0]
        self.assertEqual((h.maxBytes, h.backupCount), (250_000, 2))

    def test_defaults_and_nonsense(self):
        setup_logging(Path(self.tmp.name), Config())
        self.assertEqual(self.root.level, logging.INFO)
        self.assertEqual((self.files()[0].maxBytes, self.files()[0].backupCount), (1_000_000, 5))
        for h in self.root.handlers + self.audit.handlers:
            h.close()
        self.root.handlers.clear(); self.audit.handlers.clear()
        setup_logging(Path(self.tmp.name), Config(log_level="laut", log_max_kb=1, log_keep=999))
        self.assertEqual(self.root.level, logging.INFO)                         # unbekannte Stufe: info
        self.assertEqual((self.files()[0].maxBytes, self.files()[0].backupCount), (100_000, 50))   # Grenzen

    def test_warning_level_hides_info(self):
        setup_logging(Path(self.tmp.name), Config(log_level="warning"))
        self.assertFalse(logging.getLogger("phosphor.x").isEnabledFor(logging.INFO))
        self.assertTrue(logging.getLogger("phosphor.x").isEnabledFor(logging.WARNING))

    def test_reads_the_config_file_when_not_given(self):
        base = Path(self.tmp.name)
        Config(log_keep=3).save(base / "config" / "bbs.json")
        setup_logging(base)
        self.assertEqual(self.files()[0].backupCount, 3)


class BinkpTests(unittest.TestCase):
    class Mgr:
        class server:
            config = Config(binkp_timeout=90, binkp_session_minutes=30)

    def make(self, mgr):
        async def go():
            return binkp.Session(None, None, mgr, True)
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(go())
        finally:
            loop.close()

    def test_timeouts_come_from_the_settings(self):
        s = self.make(self.Mgr())
        self.assertEqual((s.idle_timeout, s.session_timeout), (90.0, 1800.0))

    def test_old_managers_without_a_server_keep_the_defaults(self):
        s = self.make(object())
        self.assertEqual((s.idle_timeout, s.session_timeout), (binkp.IDLE_TIMEOUT, binkp.SESSION_TIMEOUT))

    def test_values_are_clamped(self):
        class M:
            class server:
                config = Config(binkp_timeout=1, binkp_session_minutes=9999)
        s = self.make(M())
        self.assertEqual((s.idle_timeout, s.session_timeout), (10.0, 240 * 60.0))


class ReachTests(unittest.TestCase):
    def test_listening_and_closed_ports(self):
        srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1)
        free = socket.socket(); free.bind(("127.0.0.1", 0)); closed = free.getsockname()[1]; free.close()
        try:
            got = gui_overview.reach(Config(port=srv.getsockname()[1], ssh_port=closed, web_port=0))
        finally:
            srv.close()
        self.assertEqual(got, {"port": True, "ssh_port": False})

    def test_keys_match_the_panel(self):
        self.assertEqual(tuple(gui.PORT_KEYS), gui_overview.PORT_KEYS)


class LocationTests(unittest.TestCase):
    def test_variable_and_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "config").mkdir()
            s = BBSServer(Path(tmp), Config(host="127.0.0.1", port=0, bbs_location="Berlin"))
            try:
                from phosphor.session import Session
                fake = Session.ctx.__get__(type("S", (), {"server": s, "user": None, "level": 0, "node": 1, "time_left": lambda self: None})())
                self.assertEqual(fake()["BL"], "Berlin")
            finally:
                s.db.close()
        keys = [f[0] for g in gui.GROUPS for f in g[1]]
        for k in ("bbs_location", "log_level", "log_max_kb", "log_keep", "binkp_timeout", "binkp_session_minutes"):
            self.assertIn(k, keys)


if __name__ == "__main__":
    unittest.main()
