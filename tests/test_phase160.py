"""Monitor: Verbindungen ohne IP-Adresse mitschreiben, Bericht je Zeitraum, altes löschen."""
import tempfile
import time
import unittest
from pathlib import Path

from phosphor import monitor
from phosphor.db import Database


class MonitorTests(unittest.TestCase):
    def test_record_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            db = Database(base / "bbs.db")
            try:
                key = monitor.who(base, "203.0.113.7")
                self.assertEqual(key, monitor.who(base, "203.0.113.7"))
                self.assertNotIn("203", key.split(".")[0] if "." in key else "")
                for user in (1, None):
                    db.connection_close(db.connection_open(key, "telnet"), user)
                db.count_rejected()
                db.count_rejected()
                db.log_received("21:1/1", 3, 4096)
                r = monitor.report(base, db, 7)
                t = r["totals"]
                self.assertEqual((t["connections"], t["logins"], t["dropped"], t["addresses"], t["rejected"]), (2, 1, 1, 1, 2))
                self.assertEqual(len(r["days"]), 7)
                self.assertEqual(r["networks"][0]["files"], 3)
                self.assertNotIn("203.0.113.7", str(db.conn.execute("SELECT * FROM connections").fetchall()[0][:]))
                db.conn.execute("UPDATE connections SET at=?", (int(time.time()) - 100 * 86400,))
                db.monitor_prune(monitor.KEEP_DAYS)
                self.assertEqual(monitor.report(base, db, 90)["totals"]["connections"], 0)
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main()
