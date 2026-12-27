"""E-Mails an den Sysop: neue Anmeldung und Statistik."""
import asyncio
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

from phosphor import report
from phosphor.config import Config
from phosphor.db import Database


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        cfg = Config()
        cfg.report_email, cfg.relay_host, cfg.relay_from = "sysop@example.org", "mail.example.org", "bbs@example.org"
        cfg.report_days, cfg.notify_email_new_user, cfg.default_lang = 7, True, "de"
        db = Database(self.base / "bbs.db")
        db.create_user("Anna", "x", level=10)
        self.server = types.SimpleNamespace(config=cfg, db=db, base_dir=self.base, audit=lambda text: None)

    def run_all(self, start):
        async def go():
            start()
            while report._tasks:
                await asyncio.gather(*list(report._tasks))
        with mock.patch.object(report, "send_via_relay") as send:
            asyncio.run(go())
        return send

    def test_report_once_per_week(self):
        now = int(time.time()) + 5
        send = self.run_all(lambda: report.tick(self.server, now))
        self.assertIn("Neue Benutzer: 1 (Anna)", send.call_args[0][3])
        self.assertFalse(self.run_all(lambda: report.tick(self.server, now + 2 * 3600)).called)
        self.assertTrue(self.run_all(lambda: report.tick(self.server, now + 8 * 86400)).called)

    def test_new_user_without_private_data(self):
        user = {"handle": "Bert", "location": "Kiel", "email": "bert@example.org", "real_name": "Bert Meier"}
        body = self.run_all(lambda: report.new_user(self.server.config, user, "telnet")).call_args[0][3]
        self.assertIn("Bert", body)
        self.assertNotIn("bert@example.org", body)
        self.assertNotIn("Meier", body)
        self.server.config.report_email = ""
        self.assertFalse(self.run_all(lambda: report.new_user(self.server.config, user, "telnet")).called)


if __name__ == "__main__":
    unittest.main()
