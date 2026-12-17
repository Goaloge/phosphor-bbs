"""GUI-Verwaltung von Umfragen und BBS-Liste (Data-Schicht und HTTP)."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import extras
from phosphor.db import Database
from phosphor.gui_admin import Data
import test_gui_admin
from test_gui_admin import make_instance


class PollAdminTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = make_instance(self.tmp.name)
        self.d = Data(self.base)

    def tearDown(self):
        self.tmp.cleanup()

    def err(self, fn, *a, **k):
        with self.assertRaises(ValueError) as cm:
            fn(*a, **k)
        return str(cm.exception)

    def test_create_list_close_delete(self):
        pid = self.d.poll_create("Lieblingsfarbe?", ["Rot", "  Grün ", "", "Blau"], 20)["id"]
        polls = self.d.polls()["polls"]
        self.assertEqual(len(polls), 1)
        p = polls[0]
        self.assertEqual((p["id"], p["question"], p["min_level"], p["closed"], p["votes"]), (pid, "Lieblingsfarbe?", 20, False, 0))
        self.assertEqual([o["text"] for o in p["options"]], ["Rot", "Grün", "Blau"])             # leere Zeile weg, getrimmt
        self.d.poll_close(pid, True)
        self.assertTrue(self.d.polls()["polls"][0]["closed"])
        self.d.poll_close(pid, False)
        self.assertFalse(self.d.polls()["polls"][0]["closed"])
        self.d.poll_delete(pid)
        self.assertEqual(self.d.polls()["polls"], [])

    def test_results_show_votes_but_not_voters(self):
        pid = self.d.poll_create("Q?", ["a", "b"])["id"]
        db = Database(self.base / "data" / "bbs.db")
        alice = next(u["id"] for u in db.list_users() if u["handle"] == "alice")
        db.poll_vote(pid, alice, db.poll_options(pid)[1]["id"], 20)
        db.close()
        p = self.d.polls()["polls"][0]
        self.assertEqual((p["votes"], [o["votes"] for o in p["options"]]), (1, [0, 1]))
        self.assertNotIn("alice", repr(p))

    def test_validation(self):
        self.assertIn("leer", self.err(self.d.poll_create, "  ", ["a", "b"]))
        self.assertIn("2 bis 10", self.err(self.d.poll_create, "Q?", ["nur eine"]))
        self.assertIn("2 bis 10", self.err(self.d.poll_create, "Q?", ["a", "", "  "]))
        self.assertIn("2 bis 10", self.err(self.d.poll_create, "Q?", ["x%d" % n for n in range(11)]))
        self.assertIn("Liste", self.err(self.d.poll_create, "Q?", "a\nb"))
        self.assertIn("Text erwartet", self.err(self.d.poll_create, "Q?", ["a", 5]))
        self.assertIn("Steuerzeichen", self.err(self.d.poll_create, "Q?\x1b[31m", ["a", "b"]))
        self.assertIn("höchstens 120", self.err(self.d.poll_create, "x" * 121, ["a", "b"]))
        self.assertIn("höchstens 60", self.err(self.d.poll_create, "Q?", ["a", "y" * 61]))
        self.assertIn("zwischen 0 und 255", self.err(self.d.poll_create, "Q?", ["a", "b"], 300))
        self.assertIn("ganze Zahl", self.err(self.d.poll_create, "Q?", ["a", "b"], "abc"))
        self.assertEqual(self.d.polls()["polls"], [])                                              # nichts halb angelegt
        self.assertIn("nicht gefunden", self.err(self.d.poll_close, 999, True))
        self.assertIn("Ja oder Nein", self.err(self.d.poll_close, 1, "ja"))
        self.assertIn("nicht gefunden", self.err(self.d.poll_delete, 999))

    def test_open_poll_cap(self):
        for n in range(extras.POLL_OPEN_MAX):
            self.d.poll_create("Q%d" % n, ["a", "b"])
        self.assertIn("offene Umfragen", self.err(self.d.poll_create, "zu viel", ["a", "b"]))
        first = self.d.polls()["polls"][0]["id"]
        self.d.poll_close(first, True)                                                             # geschlossene zählen nicht
        self.d.poll_create("jetzt geht es", ["a", "b"])

    def test_audit_log_has_poll_actions(self):
        pid = self.d.write("poll_create", {"question": "Q?", "options": ["a", "b"]})["id"]
        self.d.write("poll_close", {"id": pid, "closed": True})
        self.d.write("poll_delete", {"id": pid})
        log = (self.base / "data" / "logs" / "audit.log").read_text(encoding="utf-8")
        for text in ("[GUI] created poll #%d: Q?" % pid, "[GUI] closed poll #%d" % pid, "[GUI] deleted poll #%d" % pid):
            self.assertIn(text, log)


class BbsAdminTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = make_instance(self.tmp.name)
        self.d = Data(self.base)

    def tearDown(self):
        self.tmp.cleanup()

    def err(self, fn, *a, **k):
        with self.assertRaises(ValueError) as cm:
            fn(*a, **k)
        return str(cm.exception)

    def suggest(self, name="Vorschlag", host="v.example.com"):
        db = Database(self.base / "data" / "bbs.db")
        alice = next(u["id"] for u in db.list_users() if u["handle"] == "alice")
        bid = db.add_bbs(name, host, 23, "", "", "", alice, "pending")
        db.close()
        return bid

    def test_create_edit_approve_delete(self):
        bid = self.d.bbs_save(None, name="Retro Box", host="Retro.Example.com", port="2323", sysop="Rudi",
                              software="Mystic", description="Alles retro")["id"]
        r = self.d.bbslist("ok")
        self.assertEqual(r["counts"], {"ok": 1, "pending": 0})
        e = r["entries"][0]
        self.assertEqual((e["name"], e["host"], e["port"], e["status"]), ("Retro Box", "retro.example.com", 2323, "ok"))   # Sysop trägt direkt ein
        self.d.bbs_save(bid, name="Retro Box 2", host="retro.example.com", port=23)
        self.assertEqual(self.d.bbslist("ok")["entries"][0]["name"], "Retro Box 2")
        self.assertEqual(self.d.bbslist("ok")["entries"][0]["port"], 23)
        self.d.bbs_status(bid, "pending")
        self.assertEqual(self.d.bbslist("ok")["counts"], {"ok": 0, "pending": 1})
        self.d.bbs_status(bid, "ok")
        self.d.bbs_delete(bid)
        self.assertEqual(self.d.bbslist("ok")["counts"], {"ok": 0, "pending": 0})

    def test_approving_a_user_suggestion(self):
        bid = self.suggest()
        r = self.d.bbslist("pending")
        self.assertEqual((r["entries"][0]["adder"], r["counts"]), ("alice", {"ok": 0, "pending": 1}))
        self.assertEqual(self.d.bbslist("ok")["entries"], [])
        self.d.bbs_status(bid, "ok")
        self.assertEqual([b["name"] for b in self.d.bbslist("ok")["entries"]], ["Vorschlag"])

    def test_validation(self):
        ok = dict(name="X", host="x.example.com")
        for host in ("", "not a host", "http://x.com", "x.com:23", "a_b.com", "1.2.3", "evil|1.com"):
            self.assertTrue(self.err(self.d.bbs_save, None, **dict(ok, host=host)), host)
        self.assertIn("leer", self.err(self.d.bbs_save, None, name=" ", host="x.example.com"))
        self.assertIn("Port", self.err(self.d.bbs_save, None, port=0, **ok))
        self.assertIn("Port", self.err(self.d.bbs_save, None, port=70000, **ok))
        self.assertIn("Port", self.err(self.d.bbs_save, None, port="abc", **ok))
        self.assertIn("Steuerzeichen", self.err(self.d.bbs_save, None, sysop="a\x1bb", **ok))
        self.assertIn("höchstens 40", self.err(self.d.bbs_save, None, name="n" * 41, host="x.example.com"))
        self.assertIn("höchstens 70", self.err(self.d.bbs_save, None, description="d" * 71, **ok))
        self.assertEqual(self.d.bbslist("ok")["counts"], {"ok": 0, "pending": 0})
        self.assertIn("Status", self.err(self.d.bbslist, "alle"))
        self.assertIn("Status", self.err(self.d.bbs_status, 1, "deleted"))
        for fn, args in ((self.d.bbs_status, (999, "ok")), (self.d.bbs_delete, (999,))):
            self.assertIn("nicht gefunden", self.err(fn, *args))
        self.assertIn("nicht gefunden", self.err(self.d.bbs_save, 999, **ok))

    def test_duplicate_addresses_are_refused(self):
        self.d.bbs_save(None, name="Eins", host="dup.example.com", port=23)
        self.assertIn("schon", self.err(self.d.bbs_save, None, name="Zwei", host="DUP.example.com", port=23))
        other = self.d.bbs_save(None, name="Zwei", host="dup.example.com", port=2323)["id"]
        self.assertIn("schon", self.err(self.d.bbs_save, other, name="Zwei", host="dup.example.com", port=23))   # beim Ändern auch
        self.d.bbs_save(other, name="Zwei neu", host="dup.example.com", port=2323)                               # sich selbst ändern geht
        self.assertEqual(self.d.bbslist("ok")["counts"]["ok"], 2)

    def test_default_port_and_list_cap(self):
        self.d.bbs_save(None, name="Standard", host="std.example.com", port=None)
        self.assertEqual(self.d.bbslist("ok")["entries"][0]["port"], 23)
        db = Database(self.base / "data" / "bbs.db")
        with db.conn:
            for n in range(extras.BBS_MAX - 1):
                db.conn.execute("INSERT INTO bbs_list (name,host,port,status,created) VALUES ('x',?,23,'ok',0)", ("h%d.example.com" % n,))
        db.close()
        self.assertIn("voll", self.err(self.d.bbs_save, None, name="Zu viel", host="zuviel.example.com"))

    def test_update_bbs_db_rules(self):
        db = Database(self.base / "data" / "bbs.db")
        a = db.add_bbs("A", "a.example.com", 23, "", "", "", None, "ok")
        b = db.add_bbs("B", "b.example.com", 23, "", "", "", None, "ok")
        self.assertTrue(db.update_bbs(a, name="A2"))
        self.assertFalse(db.update_bbs(a, host="b.example.com"))                                    # Adresse schon vergeben
        self.assertEqual(db.get_bbs(a)["host"], "a.example.com")
        with self.assertRaises(ValueError):
            db.update_bbs(a, status="ok")                                                           # Status nur über set_bbs_status
        with self.assertRaises(ValueError):
            db.update_bbs(a)
        db.close()

    def test_audit_log_has_bbs_actions(self):
        bid = self.d.write("bbs_save", {"id": None, "name": "A", "host": "a.example.com", "port": 23})["id"]
        self.d.write("bbs_status", {"id": bid, "status": "pending"})
        self.d.write("bbs_delete", {"id": bid})
        log = (self.base / "data" / "logs" / "audit.log").read_text(encoding="utf-8")
        for text in ("[GUI] added BBS a.example.com:23", "[GUI] unapproved BBS a.example.com:23", "[GUI] deleted BBS a.example.com:23"):
            self.assertIn(text, log)


class ExtrasHttpTests(test_gui_admin.DataHttpTests):
    def test_polls_and_bbs_over_http(self):
        code, r = self.call("/api/op/poll_create", {"question": "HTTP?", "options": ["ja", "nein"], "min_level": 0})
        self.assertEqual(code, 200, r)
        pid = r["id"]
        code, r = self.call("/api/q/polls")
        self.assertEqual((code, [p["question"] for p in r["polls"]]), (200, ["HTTP?"]))
        self.assertEqual(self.call("/api/op/poll_create", {"question": "x", "options": ["nur"]})[0], 400)
        self.assertEqual(self.call("/api/op/polls", {})[0], 400)                                    # Lesen ist keine Aktion
        self.assertEqual(self.call("/api/q/poll_delete?id=%d" % pid)[0], 400)                       # GET ändert nichts
        self.assertEqual(self.call("/api/q/polls", token=False)[0], 401)
        self.assertEqual(self.call("/api/op/poll_delete", {"id": pid}, token=False)[0], 401)
        self.assertEqual(self.call("/api/op/poll_delete", {"id": pid})[0], 200)
        code, r = self.call("/api/op/bbs_save", {"name": "H", "host": "h.example.com", "port": 23})
        self.assertEqual(code, 200, r)
        bid = r["id"]
        code, r = self.call("/api/q/bbslist?status=ok")
        self.assertEqual((code, [b["host"] for b in r["entries"]]), (200, ["h.example.com"]))
        self.assertEqual(self.call("/api/q/bbslist?status=bogus")[0], 400)
        self.assertEqual(self.call("/api/q/bbs_delete?id=%d" % bid)[0], 400)
        self.assertEqual(self.call("/api/op/bbs_delete", {"id": bid})[0], 200)
        self.assertEqual(self.call("/api/q/bbslist?status=ok")[1]["counts"]["ok"], 0)

    def test_page_has_the_new_tabs(self):
        html = (Path(__file__).resolve().parent.parent / "phosphor" / "gui_static" / "index.html").read_text(encoding="utf-8")
        self.assertIn('await op("bbs_save", collect()); return op("bbs_status"', html)                 # Freigeben speichert zuerst
        for needle in ('["polls","Umfragen"]', '["bbs","BBS-Liste"]', "function viewPolls", "function viewBbs", 'op("poll_create"', 'op("bbs_save"'):
            self.assertIn(needle, html)


for _name in [n for n in dir(test_gui_admin.DataHttpTests) if n.startswith("test_") and n not in ("test_polls_and_bbs_over_http", "test_page_has_the_new_tabs")]:
    setattr(ExtrasHttpTests, _name, None)

if __name__ == "__main__":
    unittest.main()
