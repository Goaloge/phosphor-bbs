"""Tests der Datenverwaltung in der Steuer-Oberfläche (Benutzer, Gruppen, Bereiche)."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import auth, gui
from phosphor.config import Config
from phosphor.db import Database
from phosphor.gui_admin import Data

import os
os.environ["PHOSPHOR_NO_UPDATE_CHECK"] = "1"      # Tests fragen nicht bei GitHub nach


def make_instance(td: str) -> Path:
    base = Path(td) / "inst"
    Config(sysop_name="Chef").save(base / "config" / "bbs.json")
    db = Database(base / "data" / "bbs.db")
    db.create_user("Chef", auth.hash_password("geheim1234"), level=255)
    db.create_user("alice", auth.hash_password("alicepass1"), level=20, email="a@example.org")
    db.close()
    return base


class DataTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = make_instance(self.tmp.name)
        self.d = Data(self.base)
        self.alice = next(u["id"] for u in self.d.users()["users"] if u["handle"] == "alice")
        self.chef = next(u["id"] for u in self.d.users()["users"] if u["handle"] == "Chef")

    def tearDown(self):
        self.tmp.cleanup()

    def err(self, fn, *a, **k):
        with self.assertRaises(ValueError) as cm:
            fn(*a, **k)
        return str(cm.exception)

    # -- Benutzer
    def test_list_search_and_detail(self):
        r = self.d.users()
        self.assertEqual((r["total"], r["all"]), (2, 2))
        self.assertEqual([u["handle"] for u in self.d.users(q="ALI")["users"]], ["alice"])
        self.assertEqual(self.d.users(q="example.org")["total"], 1)                 # Suche auch in der E-Mail
        u = self.d.user(self.alice)
        self.assertNotIn("pw_hash", u)
        self.assertEqual((u["level"], u["email"], u["balance_mb"]), (20, "a@example.org", 5.0))

    def test_create_user_rules(self):
        r = self.d.user_create("Bob Neu", "bobspass1", level=30)
        self.assertEqual(self.d.user(r["id"])["level"], 30)
        db = Database(self.base / "data" / "bbs.db")
        self.assertTrue(auth.verify_password("bobspass1", db.get_user(r["id"])["pw_hash"]))
        db.close()
        self.assertIn("schon", self.err(self.d.user_create, "BOB neu", "bobspass1"))          # Groß-/Kleinschreibung egal
        self.assertIn("Name", self.err(self.d.user_create, "ab", "bobspass1"))
        self.assertIn("Name", self.err(self.d.user_create, "NEW", "bobspass1"))               # reserviert
        self.assertIn("Passwort", self.err(self.d.user_create, "Carla", "kurz"))
        self.assertIn("Stufe", self.err(self.d.user_create, "Carla", "carlapass1", level=999))
        self.assertIn("Steuerzeichen", self.err(self.d.user_create, "Do\nra", "dorapass12"))

    def test_update_validates_and_clears_overrides(self):
        self.d.user_update(self.alice, level="50", time_limit="30", dl_limit_mb=100, ratio_factor=3, ratio_free=True,
                           location="Köln", locked=False)
        u = self.d.user(self.alice)
        self.assertEqual((u["level"], u["time_limit"], u["dl_limit_mb"], u["ratio_factor"], u["ratio_free"]), (50, 30, 100, 3, True))
        self.d.user_update(self.alice, time_limit="", dl_limit_mb=None, ratio_factor="")        # leer = Standard
        u = self.d.user(self.alice)
        self.assertEqual((u["time_limit"], u["dl_limit_mb"], u["ratio_factor"]), (None, None, None))
        for bad in ({"level": 256}, {"level": "x"}, {"time_limit": 5000}, {"ratio_factor": 101}, {"locked": "ja"},
                    {"lang": "fr"}, {"email": "x" * 101}, {"pw_hash": "!"}, {"system": 1}):
            self.assertTrue(self.err(self.d.user_update, self.alice, **bad), bad)
        self.assertEqual(self.d.user(self.alice)["level"], 50)                                   # nichts Halbes

    def test_last_sysop_is_protected(self):
        self.assertIn("letzte", self.err(self.d.user_update, self.chef, locked=True))
        self.assertIn("letzte", self.err(self.d.user_update, self.chef, level=100))
        self.assertIn("letzte", self.err(self.d.user_delete, self.chef))
        self.d.user_update(self.alice, level=200)                                                # zweiter Sysop
        self.d.user_update(self.chef, level=100)                                                 # jetzt erlaubt
        self.assertIn("letzte", self.err(self.d.user_delete, self.alice))
        self.d.user_update(self.chef, level=255)
        self.d.user_delete(self.alice)

    def test_password_credits_delete_and_unknown_user(self):
        self.d.user_password(self.alice, "ganzneu123")
        db = Database(self.base / "data" / "bbs.db")
        self.assertTrue(auth.verify_password("ganzneu123", db.get_user(self.alice)["pw_hash"]))
        db.close()
        self.assertIn("Passwort", self.err(self.d.user_password, self.alice, "x"))
        self.d.user_credits(self.alice, 20)
        self.d.user_credits(self.alice, -5)
        self.assertEqual(self.d.user(self.alice)["balance_mb"], 20.0)
        self.assertTrue(self.err(self.d.user_credits, self.alice, 0))
        self.assertTrue(self.err(self.d.user_credits, self.alice, 10 ** 8))
        self.d.user_delete(self.alice)
        self.assertEqual(self.d.users()["all"], 1)                                               # Name entfernt, Konto weg
        db = Database(self.base / "data" / "bbs.db")
        row = db.get_user(self.alice)
        db.close()
        self.assertEqual((row["pw_hash"], row["email"], row["locked"]), ("!", "", 1))
        self.assertIn("nicht gefunden", self.err(self.d.user, 99999))

    def test_system_account_is_hidden_and_untouchable(self):
        db = Database(self.base / "data" / "bbs.db")
        sys_id = db.network_user_id()
        db.close()
        self.assertNotIn(sys_id, [u["id"] for u in self.d.users()["users"]])
        self.assertIn("nicht gefunden", self.err(self.d.user_update, sys_id, level=255))
        self.assertIn("nicht gefunden", self.err(self.d.user_delete, sys_id))

    # -- Gruppen
    def test_groups_members_and_user_groups(self):
        g = self.d.group_save(None, name="vips", description="Stammgäste", ratio_factor="4", extra_minutes=30, extra_dl_mb=100)
        self.d.group_members(g["id"], [self.alice, self.chef])
        data = self.d.groups()
        self.assertEqual([(x["name"], x["members"], x["ratio_factor"]) for x in data["groups"]], [("vips", 2, 4)])
        self.assertEqual(sorted(data["groups"][0]["member_ids"]), sorted([self.alice, self.chef]))
        g2 = self.d.group_save(None, name="crew")
        self.d.user_groups(self.alice, [g2["id"]])                                               # ersetzt die Mitgliedschaft
        self.assertEqual(self.d.user(self.alice)["groups"], [g2["id"]])
        self.assertEqual(next(x for x in self.d.groups()["groups"] if x["name"] == "crew")["member_ids"], [self.alice])
        self.d.group_save(g["id"], name="vips2", extra_minutes=0, ratio_free=True)
        self.assertEqual(next(x for x in self.d.groups()["groups"] if x["id"] == g["id"])["ratio_free"], True)
        self.d.group_delete(g["id"])
        self.assertEqual([x["name"] for x in self.d.groups()["groups"]], ["crew"])

    def test_group_validation(self):
        self.d.group_save(None, name="vips")
        self.assertIn("schon", self.err(self.d.group_save, None, name="VIPS"))
        other = self.d.group_save(None, name="other")
        self.assertIn("schon", self.err(self.d.group_save, other["id"], name="vips"))
        for bad in ("a", "mit leer", "x-y", "ä" * 3, "n" * 25):
            self.assertIn("Name", self.err(self.d.group_save, None, name=bad), bad)
        self.assertTrue(self.err(self.d.group_save, None, name="okname", ratio_factor=500))
        self.assertTrue(self.err(self.d.group_members, other["id"], [9999]))
        self.assertTrue(self.err(self.d.user_groups, self.alice, [9999]))
        self.assertTrue(self.err(self.d.group_delete, 9999))

    # -- Bereiche
    def test_message_area_lifecycle_with_acs_and_groups(self):
        g = self.d.group_save(None, name="vips")["id"]
        r = self.d.area_save("m", None, tag="Tech_Talk", name="Technik", description="Alles Technische",
                             read_level=5, write_level=20, acs="g:vips | s100", post_acs="s50", group_ids=[g])
        areas = self.d.areas("m")["areas"]
        a = next(x for x in areas if x["id"] == r["id"])
        self.assertEqual((a["tag"], a["read_level"], a["write_level"], a["acs"], a["group_ids"]), ("tech_talk", 5, 20, "g:vips | s100", [g]))
        self.d.area_save("m", r["id"], name="Technik 2", read_level=0, write_level=10, group_ids=[])
        a = next(x for x in self.d.areas("m")["areas"] if x["id"] == r["id"])
        self.assertEqual((a["name"], a["tag"], a["acs"], a["group_ids"]), ("Technik 2", "tech_talk", "", []))   # Kürzel bleibt
        self.d.area_delete("m", r["id"])
        self.assertNotIn(r["id"], [x["id"] for x in self.d.areas("m")["areas"]])

    def test_file_area_and_validation(self):
        r = self.d.area_save("f", None, tag="tools", name="Werkzeuge", download_level=30, upload_level=40, free_dl=True,
                             download_acs="s30 !g:banned")
        a = next(x for x in self.d.areas("f")["areas"] if x["id"] == r["id"])
        self.assertEqual((a["download_level"], a["upload_level"], a["free_dl"], a["download_acs"]), (30, 40, True, "s30 !g:banned"))
        msg = self.err(self.d.area_save, "f", None, tag="x1", name="Y", acs="s20 &&")
        self.assertIn("Zugriffs-Ausdruck „sehen/lesen“", msg)
        for kind, kw in (("m", dict(tag="a", name="x")), ("m", dict(tag="Ä-x", name="x")), ("m", dict(tag="ok", name="")),
                         ("m", dict(tag="ok", name="x", read_level=300)), ("m", dict(tag="general", name="x")),
                         ("f", dict(tag="utils", name="x")), ("x", dict(tag="ok", name="x")),
                         ("m", dict(tag="ok2", name="x", group_ids=[999]))):
            self.assertTrue(self.err(self.d.area_save, kind, None, **kw), (kind, kw))
        self.assertTrue(self.err(self.d.area_save, "m", 99999, name="x"))                        # unbekannte Nummer

    def test_non_empty_area_cannot_be_deleted(self):
        db = Database(self.base / "data" / "bbs.db")
        area = db.areas(255, 0)[0]
        db.post_message(area["id"], self.alice, "Hallo", "Text")
        db.close()
        self.assertIn("nicht leer", self.err(self.d.area_delete, "m", area["id"]))

    def test_dispatch_allowlist_and_audit(self):
        self.assertTrue(self.err(self.d.read, "_config", {}))
        self.assertTrue(self.err(self.d.write, "_db", {}))
        self.assertTrue(self.err(self.d.write, "users", {}))                                     # Lesen ist keine Aktion
        self.d.write("group_save", {"id": None, "name": "auditme"})
        self.d.write("user_update", {"id": self.alice, "level": 77})
        log = (self.base / "data" / "logs" / "audit.log").read_text(encoding="utf-8")
        self.assertIn("[GUI] created group auditme", log)
        self.assertIn("[GUI] set level of alice to 77", log)
        self.assertNotIn("alicepass1", log)

    def test_works_while_the_bbs_holds_the_database(self):
        holder = Database(self.base / "data" / "bbs.db")                                         # wie die laufende BBS
        holder.conn.execute("BEGIN")
        holder.conn.execute("SELECT * FROM users").fetchall()
        self.d.user_update(self.alice, level=21)                                                 # WAL: Lesen blockiert Schreiben nicht
        holder.conn.execute("COMMIT")
        self.assertEqual(holder.get_user(self.alice)["level"], 21)
        holder.close()


class DataHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = make_instance(cls.tmp.name)
        cls.token = "tok" * 8
        cls.state = gui.GuiState(cls.base, cls.token, 0)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), lambda *a, **k: None)
        cls.state.port = cls.httpd.server_address[1]
        cls.httpd.RequestHandlerClass = gui.make_handler(cls.state)
        cls.httpd.daemon_threads = True
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.url = "http://127.0.0.1:%d" % cls.state.port

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.tmp.cleanup()

    def call(self, path, body=None, token=True):
        h = {"X-Token": self.token} if token else {}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
        try:
            with urllib.request.urlopen(urllib.request.Request(self.url + path, data=data, headers=h), timeout=30) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_requires_token_and_post(self):
        self.assertEqual(self.call("/api/q/users", token=False)[0], 401)
        self.assertEqual(self.call("/api/op/user_delete", {"id": 1}, token=False)[0], 401)
        self.assertEqual(self.call("/api/op/users", {})[0], 400)                    # Lesefunktion nicht als Aktion
        self.assertEqual(self.call("/api/q/user_delete?id=2")[0], 400)              # Aktion nicht als Abfrage (GET ändert nichts)
        self.assertEqual(self.call("/api/q/_config")[0], 400)

    def test_flow_over_http(self):
        code, r = self.call("/api/q/users")
        self.assertEqual((code, r["total"]), (200, 2))
        code, r = self.call("/api/op/group_save", {"name": "vips"})
        self.assertEqual(code, 200, r)
        gid = r["id"]
        code, r = self.call("/api/op/area_save", {"kind": "f", "tag": "neu1", "name": "Neu", "group_ids": [gid]})
        self.assertEqual(code, 200, r)
        code, r = self.call("/api/q/areas?kind=f")
        self.assertIn("neu1", [a["tag"] for a in r["areas"]])
        code, r = self.call("/api/op/area_save", {"kind": "f", "tag": "neu1", "name": "Doppelt"})
        self.assertEqual(code, 400)
        self.assertIn("schon", r["error"])
        code, r = self.call("/api/op/user_update", {"id": 2, "bogus": 1})
        self.assertEqual(code, 400)
        code, r = self.call("/api/op/user_update", {"nonsense_arg": 1})              # falsche Argumente: sauberer Fehler
        self.assertEqual(code, 400)
        self.assertEqual(self.call("/api/q/user?id=abc")[0], 400)


if __name__ == "__main__":
    unittest.main()
