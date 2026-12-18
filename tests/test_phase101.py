"""Reiter der Übersicht: Statistik, Live-Netz, Ereignisse; gelöschte Konten zählen nicht als Benutzer (0.52.0)."""
import asyncio_quiet  # noqa: F401
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["PHOSPHOR_NO_UPDATE_CHECK"] = "1"

from phosphor import auth
from phosphor.db import Database
from phosphor.gui_admin import Data
from test_gui_admin import make_instance


class OverviewTabsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = make_instance(self.tmp.name)
        self.d = Data(self.base)

    def tearDown(self):
        self.tmp.cleanup()

    def test_deleted_account_is_not_counted(self):
        db = Database(self.base / "data" / "bbs.db")
        gone = db.create_user("weg", auth.hash_password("wegpass1234"), level=10)
        db.anonymize_user(gone)
        n = db.count_users()
        db.close()
        self.assertEqual(n, 2)                                   # Chef und alice, nicht das anonymisierte Konto
        self.assertEqual(self.d.overview()["counts"]["users"], 2)

    def test_stats(self):
        db = Database(self.base / "data" / "bbs.db")
        uid = db.get_user_by_handle("alice")["id"]
        for _ in range(3):
            db.log_call(uid, "127.0.0.1")
        db.close()
        r = self.d.read("stats", {})
        self.assertEqual(len(r["days"]), 14)
        self.assertEqual(r["days"][-1]["calls"], 3)
        self.assertEqual(sum(r["hours"]), 3)
        self.assertEqual(r["totals"]["calls"], 3)
        self.assertEqual(r["totals"]["users"], 2)
        self.assertEqual(r["days"][-1]["day"], time.strftime("%Y-%m-%d"))

    def test_network_without_ftn(self):
        r = self.d.read("network", {})
        self.assertFalse(r["enabled"])
        self.assertEqual(r["networks"][0]["links"], [])
        self.assertEqual(r["netmail_pending"], 0)

    def test_network_with_two_nets(self):
        cfg = {"enabled": True, "address": "75:49/7", "domain": "BBSnet",
               "links": [{"name": "Hub", "address": "75:49/0", "host": "hub.example.org", "poll_minutes": 30}],
               "networks": [{"name": "fidonet", "address": "2:240/8006", "links": [{"name": "Hub2", "address": "2:240/8001", "host": "hub.example.org"}]}]}
        p = self.base / "config" / "ftn.json"
        p.write_text(json.dumps(cfg))
        (self.base / "data" / "ftn" / "nets" / "fidonet" / "other").mkdir(parents=True)
        (self.base / "data" / "ftn" / "nets" / "fidonet" / "other" / "1_X.tic").write_bytes(b"x")
        r = self.d.read("network", {})
        self.assertTrue(r["enabled"])
        self.assertEqual([n["name"] for n in r["networks"]], ["Hauptnetz", "fidonet"])
        self.assertEqual(r["networks"][1]["folders"]["other"], 1)
        self.assertEqual(r["networks"][0]["links"][0]["poll_minutes"], 30)
        self.assertIsNone(r["networks"][0]["links"][0]["last"])

    def test_events_merge_and_classify(self):
        logs = self.base / "data" / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        (logs / "bbs.log").write_text(
            "2026-12-18 10:00:00,100 INFO phosphor: node 1: Verbindung von 1.2.3.4 (telnet)\n"
            "2026-12-18 10:05:00,100 INFO phosphor.ftn: FTN aktiv: 2:240/8006, 1 Link(s)\n"
            "2026-12-18 10:06:00,100 ERROR phosphor.web: kaputt\nirgendein Mist\n")
        (logs / "audit.log").write_text("2026-12-18 10:02:00,100 INFO phosphor.audit: door R started by Chef on node 1\n")
        ev = self.d.read("events", {"limit": 10})["events"]
        self.assertEqual([e["kind"] for e in ev], ["Fehler", "Netz", "Verwaltung", "Anrufer"])   # neueste zuerst
        self.assertEqual(len(self.d.read("events", {"limit": 2})["events"]), 2)

    def test_events_empty(self):
        self.assertEqual(self.d.read("events", {})["events"], [])


if __name__ == "__main__":
    unittest.main()
