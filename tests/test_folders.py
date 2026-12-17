"""Ordner (Unterordner, Sortierung, Zugriffsrechte) für Nachrichten- und Dateibereiche."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import auth
from phosphor.db import Database
from phosphor.gui_admin import Data
import test_phase2
from test_phase2 import ENTER


def names(rows):
    return [r["name"] for r in rows]


ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


async def until(c, text, timeout=12):
    """Wie Client.expect, liefert aber alles, was bis zum Text angezeigt wurde (ohne Farbcodes)."""
    end = asyncio.get_running_loop().time() + timeout
    while text not in c.buf:
        left = end - asyncio.get_running_loop().time()
        if left <= 0:
            raise AssertionError("nicht gesehen: %r in %r" % (text, c.buf[-400:]))
        data = await asyncio.wait_for(c.r.read(4096), left)
        if not data:
            raise AssertionError("Verbindung zu: %r" % text)
        c.buf += data.decode("latin-1")
    head, c.buf = c.buf.split(text, 1)
    return ANSI.sub("", head)


class FolderDbTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "x.db")
        h = auth.hash_password("password1")
        self.alice = self.db.create_user("alice", h, level=20)
        self.vip = self.db.create_user("vip", h, level=20)
        self.boss = self.db.create_user("boss", h, level=255)
        self.group = self.db.create_group("vips")
        self.db.add_to_group(self.vip, self.group)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def tree(self, kind="m"):
        """Technik/Linux/Kernel(area k1), Technik(area t1), Intern(Gruppe vips)/Plan(area p1)"""
        mk = self.db.create_area if kind == "m" else self.db.create_file_area
        tech = self.db.create_folder(kind, None, "Technik")
        linux = self.db.create_folder(kind, tech, "Linux")
        intern = self.db.create_folder(kind, None, "Intern")
        self.db.set_folder_groups(intern, kind, [self.group])
        for tag, folder in (("k1", linux), ("t1", tech), ("p1", intern)):
            aid = mk(tag, tag.upper(), "")
            self.db.move_area(kind, aid, folder)
        return tech, linux, intern

    def visible_tags(self, user, level, kind="m"):
        rows = self.db.areas(level, user) if kind == "m" else self.db.file_areas(level, user)
        return sorted(a["tag"] for a in rows if a["tag"] in ("k1", "t1", "p1"))

    # -- Sichtbarkeit
    def test_group_folder_hides_everything_below(self):
        self.tree()
        self.assertEqual(self.visible_tags(self.alice, 20), ["k1", "t1"])
        self.assertEqual(self.visible_tags(self.vip, 20), ["k1", "p1", "t1"])
        self.assertEqual(self.visible_tags(self.boss, 255), ["k1", "p1", "t1"])          # Sysops sehen alles

    def test_parent_rules_apply_to_subfolders(self):
        tech, linux, _ = self.tree()
        self.db.update_folder(tech, read_level=50)                                        # Elternordner gesperrt
        self.assertEqual(self.visible_tags(self.alice, 20), [])
        self.db.update_folder(tech, read_level=0)
        self.db.update_folder(linux, read_level=30)                                       # nur der Unterordner
        self.assertEqual(self.visible_tags(self.alice, 20), ["t1"])
        self.assertEqual(self.visible_tags(self.alice, 30), ["k1", "t1"])

    def test_acs_on_folder(self):
        tech, linux, _ = self.tree()
        self.db.update_folder(linux, acs="g:vips")
        self.assertEqual(self.visible_tags(self.alice, 20), ["t1"])
        self.assertEqual(self.visible_tags(self.vip, 20), ["k1", "p1", "t1"])

    def test_files_follow_folder_rules(self):
        _, _, intern = self.tree("f")
        area = next(a for a in self.db.all_areas("f") if a["tag"] == "p1")
        fid = self.db.add_file(area["id"], "geheim.zip", "x", 10, "a" * 64, self.boss, "ok")
        self.assertEqual(len(self.db.search_files("geheim", 20, self.alice)), 0)
        self.assertEqual(len(self.db.search_files("geheim", 20, self.vip)), 1)
        self.assertEqual(self.visible_tags(self.alice, 20, "f"), ["k1", "t1"])
        self.assertEqual([f["name"] for f in self.db.new_files(self.alice, 20)], [])
        self.assertEqual(len(self.db.new_files(self.vip, 20)), 1)

    def test_cycle_in_data_does_not_hang_and_hides(self):
        a = self.db.create_folder("m", None, "A")
        b = self.db.create_folder("m", a, "B")
        self.db.conn.execute("UPDATE folders SET parent_id=? WHERE id=?", (b, a))        # kaputte Daten
        self.assertEqual(self.db.hidden_folders("m", self.alice, 20), {a, b})

    def test_orphan_area_stays_visible(self):
        aid = self.db.create_area("orph", "Orph", "")
        self.db.conn.execute("UPDATE msg_areas SET folder_id=999 WHERE id=?", (aid,))
        self.assertIn("orph", [a["tag"] for a in self.db.areas(20, self.alice)])

    # -- Verwaltung
    def test_move_delete_and_cycle_protection(self):
        tech, linux, intern = self.tree()
        with self.assertRaises(ValueError):
            self.db.move_folder("m", tech, linux)                                         # in den eigenen Unterordner
        with self.assertRaises(ValueError):
            self.db.move_folder("m", tech, tech)
        with self.assertRaises(ValueError):
            self.db.move_folder("m", tech, 12345)
        self.assertFalse(self.db.delete_folder("m", tech))                                # nicht leer (Unterordner, Bereich)
        self.db.move_folder("m", linux, intern)
        self.assertEqual(self.db.folder_descendants("m", intern), {linux})
        self.assertFalse(self.db.delete_folder("m", linux))                               # Bereich k1 liegt darin
        k1 = next(a for a in self.db.all_areas("m") if a["tag"] == "k1")
        self.db.move_area("m", k1["id"], None)
        self.assertTrue(self.db.delete_folder("m", linux))
        self.assertEqual(self.db.folder_groups(intern, "m")[0]["name"], "vips")

    def test_reorder_folders_and_areas(self):
        a, b, c = (self.db.create_folder("m", None, n) for n in ("A", "B", "C"))
        self.assertEqual(names(self.db.list_folders("m")), ["A", "B", "C"])
        self.assertTrue(self.db.reorder("m", "folder", c, -1))
        self.assertEqual(names(self.db.list_folders("m")), ["A", "C", "B"])
        self.assertFalse(self.db.reorder("m", "folder", a, -1))                           # schon oben
        self.assertFalse(self.db.reorder("m", "folder", b, 1))                            # schon unten
        self.assertTrue(self.db.reorder("m", "folder", a, 1))
        self.assertEqual(names(self.db.list_folders("m")), ["C", "A", "B"])
        ids = [self.db.create_area("z%d" % i, "Z%d" % i, "") for i in range(3)]
        for i in ids:
            self.db.move_area("m", i, a)
        self.assertEqual([x["name"] for x in self.db.all_areas("m") if x["folder_id"] == a], ["Z0", "Z1", "Z2"])
        self.db.reorder("m", "area", ids[2], -1)
        self.assertEqual([x["name"] for x in self.db.all_areas("m") if x["folder_id"] == a], ["Z0", "Z2", "Z1"])
        # Geschwister anderer Ebenen bleiben unberührt
        sub = self.db.create_folder("m", a, "Sub")
        top = [f["name"] for f in self.db.list_folders("m") if f["parent_id"] is None]
        self.assertEqual(top, ["C", "A", "B"])
        self.assertEqual(self.db.folder_descendants("m", a), {sub})

    def test_kinds_are_separate(self):
        self.db.create_folder("m", None, "Nur Nachrichten")
        self.assertEqual(self.db.list_folders("f"), [])
        with self.assertRaises(ValueError):
            self.db.move_area("f", 1, self.db.list_folders("m")[0]["id"])                 # Ordner einer anderen Art

    def test_new_areas_and_folders_are_appended(self):
        a = self.db.create_folder("m", None, "Zeta")
        b = self.db.create_folder("m", None, "Alpha")                                     # später angelegt, aber unten
        self.assertEqual(names(self.db.list_folders("m")), ["Zeta", "Alpha"])


class MigrationRaceTests(unittest.TestCase):
    """Zwei Prozesse (BBS und Steuer-Oberfläche) öffnen eine ältere Datenbank gleichzeitig: nur einer migriert."""

    def test_concurrent_open_of_an_old_database(self):
        import threading
        from phosphor import db as dbmod
        for old in (0, 8):
            path = Path(tempfile.mkdtemp()) / "m.db"
            full = dbmod.MIGRATIONS
            if old:
                dbmod.MIGRATIONS = full[:old]
                dbmod.Database(path).close()
                dbmod.MIGRATIONS = full
            errors = []

            def go():
                try:
                    dbmod.Database(path).close()
                except Exception as exc:                         # noqa: BLE001
                    errors.append(repr(exc))

            threads = [threading.Thread(target=go) for _ in range(10)]
            [x.start() for x in threads]
            [x.join() for x in threads]
            self.assertEqual(errors, [])
            db = dbmod.Database(path)
            self.assertEqual(db.conn.execute("PRAGMA user_version").fetchone()[0], len(full))
            db.close()

    def test_failed_migration_rolls_back_completely(self):
        from phosphor import db as dbmod
        path = Path(tempfile.mkdtemp()) / "r.db"
        full = dbmod.MIGRATIONS
        dbmod.MIGRATIONS = full[:1] + ["CREATE TABLE halb (x INTEGER); INSERT INTO gibtsnicht VALUES (1);"]
        try:
            with self.assertRaises(Exception):
                dbmod.Database(path)
        finally:
            dbmod.MIGRATIONS = full
        import sqlite3
        c = sqlite3.connect(str(path))
        self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 0)
        self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='halb'").fetchone())
        c.close()


class FolderGuiDataTests(unittest.TestCase):
    def setUp(self):
        from test_gui_admin import make_instance
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Data(make_instance(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def err(self, fn, *a, **k):
        with self.assertRaises(ValueError) as cm:
            fn(*a, **k)
        return str(cm.exception)

    def test_folder_lifecycle_and_nesting(self):
        g = self.d.group_save(None, name="vips")["id"]
        tech = self.d.folder_save("m", None, name="Technik", read_level=5, acs="s5", group_ids=[g])["id"]
        linux = self.d.folder_save("m", None, name="Linux", parent_id=tech)["id"]
        area = self.d.area_save("m", None, tag="kernel", name="Kernel", folder_id=linux)["id"]
        data = self.d.areas("m")
        f = {x["id"]: x for x in data["folders"]}
        self.assertEqual((f[tech]["read_level"], f[tech]["group_ids"], f[linux]["parent_id"]), (5, [g], tech))
        self.assertEqual(next(a for a in data["areas"] if a["id"] == area)["folder_id"], linux)
        self.assertIn("nicht leer", self.err(self.d.folder_delete, "m", tech))
        self.d.folder_save("m", linux, name="Linux 2", parent_id=None)                      # nach oben verschieben
        self.assertIsNone(next(x for x in self.d.areas("m")["folders"] if x["id"] == linux)["parent_id"])
        self.d.area_save("m", area, name="Kernel", folder_id=None)
        self.d.folder_delete("m", linux)
        self.d.folder_delete("m", tech)
        self.assertEqual(self.d.areas("m")["folders"], [])

    def test_lock_and_delete_messages_mention_disconnect(self):
        uid = self.d.user_create("Gast Eins", "gastpass1", level=20)["id"]
        self.assertNotIn("getrennt", self.d.user_update(uid, real_name="X")["message"])
        self.assertIn("getrennt", self.d.user_update(uid, locked=True)["message"])
        self.assertNotIn("getrennt", self.d.user_update(uid, locked=True)["message"])      # schon gesperrt: nichts Neues
        self.assertIn("getrennt", self.d.user_delete(uid)["message"])

    def test_validation(self):
        self.assertIn("Ausdruck", self.err(self.d.folder_save, "m", None, name="X", acs="s20 &&"))
        self.assertTrue(self.err(self.d.folder_save, "m", None, name=""))
        self.assertTrue(self.err(self.d.folder_save, "m", None, name="X", read_level=300))
        self.assertTrue(self.err(self.d.folder_save, "m", None, name="X", parent_id=999))
        self.assertTrue(self.err(self.d.folder_save, "m", None, name="X", group_ids=[999]))
        self.assertTrue(self.err(self.d.area_save, "m", None, tag="ab", name="X", folder_id=999))
        a = self.d.folder_save("m", None, name="A")["id"]
        b = self.d.folder_save("m", None, name="B", parent_id=a)["id"]
        self.assertIn("sich selbst", self.err(self.d.folder_save, "m", a, name="A", parent_id=b))      # Zyklus
        self.assertIn("sich selbst", self.err(self.d.folder_save, "m", a, name="A", parent_id=a))
        fa = self.d.folder_save("f", None, name="Datei-Ordner")["id"]
        self.assertTrue(self.err(self.d.area_save, "m", None, tag="ab", name="X", folder_id=fa))      # falsche Art
        self.assertTrue(self.err(self.d.folder_delete, "f", a))
        self.assertTrue(self.err(self.d.reorder, "m", "bogus", a, 1))
        self.assertTrue(self.err(self.d.reorder, "m", "folder", a, 5))

    def test_reorder_and_audit(self):
        a = self.d.folder_save("f", None, name="A")["id"]
        b = self.d.folder_save("f", None, name="B")["id"]
        self.assertTrue(self.d.reorder("f", "folder", b, -1)["moved"])
        self.assertEqual([x["name"] for x in self.d.areas("f")["folders"]], ["B", "A"])
        self.assertFalse(self.d.reorder("f", "folder", b, -1)["moved"])
        log = (Path(self.d.base) / "data" / "logs" / "audit.log").read_text(encoding="utf-8")
        self.assertIn("[GUI] created file folder A", log)
        self.assertIn("[GUI] moved file folder", log)


class FolderFlowTests(test_phase2.Phase2Tests):
    """Die Navigation in der BBS: Telnet-Sitzung durch Ordner und Bereiche."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        db = self.db
        self.tech = db.create_folder("m", None, "Technik", "Alles Technische")
        self.linux = db.create_folder("m", self.tech, "Linux")
        self.empty = db.create_folder("m", None, "Leer")
        self.secret = db.create_folder("m", None, "Geheim")
        self.vips = db.create_group("vips")
        db.set_folder_groups(self.secret, "m", [self.vips])
        for tag, name, folder in (("kernel", "Kernel", self.linux), ("hw", "Hardware", self.tech), ("plan", "Plan", self.secret)):
            aid = db.create_area(tag, name, "")
            db.move_area("m", aid, folder)
        kernel = next(a for a in db.all_areas("m") if a["tag"] == "kernel")["id"]
        db.post_message(kernel, self.bob, "Patch", "Neuer Scheduler", None)

    async def areas_screen(self, c):
        await self.to_main(c)
        c.send("M")
        await c.expect("Messages")
        c.send("A")
        return await until(c, "Area number")

    async def test_navigate_into_nested_folders_and_back(self):
        c = await self.login("alice")
        screen = await self.areas_screen(c)
        self.assertIn("[+] Technik", screen)
        self.assertNotIn("Leer", screen)                                                  # leere Ordner nur für Sysops
        self.assertNotIn("Geheim", screen)                                                # Gruppen-Ordner verborgen
        self.assertNotIn("Plan", screen)
        c.send("1" + ENTER)                                                               # Technik
        screen = await until(c, "Area number")
        self.assertIn("Path: Technik", screen)
        self.assertIn("[+] Linux", screen)
        self.assertIn("Hardware", screen)
        c.send("1" + ENTER)                                                               # Linux
        screen = await until(c, "Area number")
        self.assertIn("Path: Technik / Linux", screen)
        self.assertIn("Kernel", screen)
        c.send("1" + ENTER)                                                               # Bereich Kernel
        await c.expect("Neuer Scheduler")
        await c.expect("[Q]uit")
        c.send("Q")
        await until(c, "Area number")
        c.send(ENTER)                                                                     # eine Ebene höher
        screen = await until(c, "Area number")
        self.assertIn("Path: Technik", screen)
        self.assertNotIn("Technik / Linux", screen)
        c.send(ENTER)
        screen = await until(c, "Area number")
        self.assertIn("[+] Technik", screen)
        self.assertNotIn("Path:", screen)
        c.send(ENTER)                                                                     # oberste Ebene: zurück ins Menü
        await c.expect("Messages")

    async def test_folder_shows_summed_counts_and_new_marker(self):
        c = await self.login("alice")
        screen = await self.areas_screen(c)
        row = [l for l in screen.splitlines() if "[+] Technik" in l][0]
        self.assertRegex(row, r"\[\+\] Technik\s+1\s+1\b")                                # 1 Nachricht, 1 neu (rekursiv)

    async def test_group_member_and_sysop_see_more(self):
        self.db.add_to_group(self.alice, self.vips)
        c = await self.login("alice")
        self.assertIn("[+] Geheim", await self.areas_screen(c))
        c2 = await self.login("bob")                                                      # Bob ist kein Mitglied
        self.assertNotIn("Geheim", await self.areas_screen(c2))

    async def test_sysop_sees_empty_folders(self):
        self.db.create_user("chef", auth.hash_password("password1"), level=255)
        c = await self.login("chef")
        screen = await self.areas_screen(c)
        self.assertIn("[+] Leer", screen)
        self.assertIn("[+] Geheim", screen)


class SysopFolderMenuTests(FolderFlowTests):
    """Ordnerverwaltung im Sysop-Menü der BBS (Menü M bzw. F im Sysop-Menü)."""

    async def admin_screen(self, c, key="M"):
        await self.to_main(c)
        c.send("S")
        await asyncio.sleep(0.3)
        c.send(key)
        return await until(c, "Enter = back: ")

    async def sysop(self):
        self.db.create_user("chef", auth.hash_password("password1"), level=255)
        return await self.login("chef")

    async def test_tree_navigation_and_path(self):
        c = await self.sysop()
        screen = await self.admin_screen(c)
        self.assertIn("[+] Technik", screen)
        self.assertIn("[+] Leer", screen)                                                  # Sysop sieht auch leere Ordner
        c.send("1" + ENTER)                                                               # Technik öffnen
        screen = await until(c, "Enter = back: ")
        self.assertIn("Folder: Technik", screen)
        self.assertIn("[+] Linux", screen)
        c.send(ENTER)                                                                     # eine Ebene hoch
        screen = await until(c, "Enter = back: ")
        self.assertNotIn("Folder:", screen)
        c.send(ENTER)
        await c.expect("Sysop")

    async def test_create_folder_and_area_inside(self):
        c = await self.sysop()
        await self.admin_screen(c)
        c.send("o" + ENTER)
        await c.expect("Folder name: ")
        c.send("Neu" + ENTER)
        await c.expect("Description: ")
        c.send(ENTER)
        await until(c, "Enter = back: ")
        folders = {f["name"]: f for f in self.db.list_folders("m")}
        self.assertIn("Neu", folders)
        self.assertIsNone(folders["Neu"]["parent_id"])
        # in den neuen Ordner wechseln: Reihenfolge der Ordner oben ist Technik, Leer, Geheim, Neu
        c.send("4" + ENTER)
        screen = await until(c, "Enter = back: ")
        self.assertIn("Folder: Neu", screen)
        c.send("o" + ENTER)                                                               # Unterordner
        await c.expect("Folder name: ")
        c.send("Tief" + ENTER)
        await c.expect("Description: ")
        c.send(ENTER)
        await until(c, "Enter = back: ")
        tief = next(f for f in self.db.list_folders("m") if f["name"] == "Tief")
        self.assertEqual(tief["parent_id"], folders["Neu"]["id"])

    async def test_reorder_with_u_and_d(self):
        c = await self.sysop()
        await self.admin_screen(c)
        order = lambda: [f["name"] for f in self.db.list_folders("m") if f["parent_id"] is None]
        self.assertEqual(order()[:2], ["Technik", "Leer"])
        c.send("d1" + ENTER)                                                              # Technik nach unten
        await until(c, "Enter = back: ")
        self.assertEqual(order()[:2], ["Leer", "Technik"])
        c.send("u2" + ENTER)                                                              # und wieder hoch
        await until(c, "Enter = back: ")
        self.assertEqual(order()[:2], ["Technik", "Leer"])

    async def test_move_area_to_other_folder(self):
        c = await self.sysop()
        await self.admin_screen(c)
        c.send("1" + ENTER)                                                               # in Technik
        await until(c, "Enter = back: ")
        # Technik enthält Unterordner Linux (1) und Bereich Hardware (2)
        c.send("m2" + ENTER)
        screen = await until(c, "Number (Enter = cancel): ")
        self.assertIn("(top level)", screen)
        self.assertIn("Technik / Linux", screen)
        c.send("0" + ENTER)                                                               # nach oben
        await until(c, "Enter = back: ")
        hw = next(a for a in self.db.all_areas("m") if a["tag"] == "hw")
        self.assertIsNone(hw["folder_id"])

    async def test_folder_cannot_move_into_itself(self):
        c = await self.sysop()
        await self.admin_screen(c)
        c.send("m1" + ENTER)                                                              # Technik verschieben
        screen = await until(c, "Number (Enter = cancel): ")
        self.assertNotIn("Technik / Linux", screen)                                       # eigene Nachfahren fehlen
        self.assertNotIn("1 Technik", screen.replace("  ", " "))
        c.send(ENTER)
        await until(c, "Enter = back: ")

    async def test_edit_folder_rights_and_delete_rules(self):
        c = await self.sysop()
        await self.admin_screen(c)
        c.send("3" + ENTER)                                                               # Geheim öffnen (Ordner 3)
        await until(c, "Enter = back: ")
        c.send("e" + ENTER)
        screen = await until(c, "> ")
        self.assertIn("Folder: Geheim", screen)
        c.send("1")                                                                       # Lesestufe
        await c.expect("New level")
        c.send("50" + ENTER)
        await until(c, "> ")
        c.send("A")                                                                       # ACS
        await c.expect("Access expression")
        c.send("s20 &&" + ENTER)                                                          # ungültig
        await until(c, "> ")
        self.assertEqual(self.db.list_folders("m")[3]["acs"], "")
        c.send("A")
        await c.expect("Access expression")
        c.send("g:vips | s100" + ENTER)
        await until(c, "> ")
        geheim = next(f for f in self.db.list_folders("m") if f["name"] == "Geheim")
        self.assertEqual((geheim["read_level"], geheim["acs"]), (50, "g:vips | s100"))
        c.send("X")                                                                       # nicht leer
        await c.expect("[y/N]")
        c.send("y")
        await c.expect("Only empty folders")
        c.send("Q")
        await until(c, "Enter = back: ")
        # leeren Ordner löschen
        c.send(ENTER)
        await until(c, "Enter = back: ")
        c.send("2" + ENTER)                                                               # Leer
        await until(c, "Enter = back: ")
        c.send("e" + ENTER)
        await until(c, "> ")
        c.send("X")
        await c.expect("[y/N]")
        c.send("y")
        await until(c, "Enter = back: ")
        self.assertNotIn("Leer", [f["name"] for f in self.db.list_folders("m")])

    async def test_normal_user_cannot_reach_admin(self):
        c = await self.login("alice")
        await self.to_main(c)
        c.send("S")
        await asyncio.sleep(0.5)
        self.assertNotIn("Folder name", c.buf)
        self.assertEqual(len(self.db.list_folders("m")), 4)


class AccountWatchTests(FolderFlowTests):
    """Sperren oder Löschen von außen (GUI-Prozess) trennt angemeldete Anrufer."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        from phosphor import server as srvmod
        self._old = srvmod.ACCOUNT_CHECK_SECONDS
        srvmod.ACCOUNT_CHECK_SECONDS = 0.1                       # nur für diesen Test schnell prüfen
        self.server._watch_task.cancel()
        self.server._watch_task = asyncio.ensure_future(self.server._watch_accounts())

    async def asyncTearDown(self):
        from phosphor import server as srvmod
        srvmod.ACCOUNT_CHECK_SECONDS = self._old
        await super().asyncTearDown()

    async def closed(self, c, timeout=6):
        try:
            while True:
                data = await asyncio.wait_for(c.r.read(4096), timeout)
                if not data:
                    return True
                c.buf += data.decode("latin-1")
        except asyncio.TimeoutError:
            return False

    async def nodes_count(self, n):
        for _ in range(40):                                      # das Aufräumen der Node läuft kurz nach dem Schließen
            if len(self.server.nodes) == n:
                break
            await asyncio.sleep(0.1)
        return len(self.server.nodes)

    async def test_locked_user_is_disconnected_with_notice(self):
        c = await self.login("alice")
        await self.to_main(c)
        self.db.update_user(self.alice, locked=1)                # so wie es die Steuer-Oberfläche tut
        self.assertTrue(await self.closed(c))
        self.assertIn("locked by the sysop", c.buf)
        self.assertEqual(await self.nodes_count(0), 0)

    async def test_deleted_user_is_disconnected(self):
        c = await self.login("bob")
        await self.to_main(c)
        self.db.update_user(self.bob, pw_hash="!")
        self.assertTrue(await self.closed(c))
        self.assertIn("no longer exists", c.buf)

    async def test_other_callers_stay_connected(self):
        a = await self.login("alice")
        b = await self.login("bob")
        await self.to_main(a)
        await self.to_main(b)
        self.db.update_user(self.alice, locked=1)
        self.assertTrue(await self.closed(a))
        b.send("W")
        await b.expect("online")
        self.assertEqual(await self.nodes_count(1), 1)

    async def test_level_change_applies_immediately(self):
        c = await self.login("alice")
        await self.to_main(c)
        sess = next(iter(self.server.nodes.values()))
        self.assertEqual(sess.user["level"], 10)
        self.db.update_user(self.alice, level=50)
        for _ in range(40):
            if sess.user["level"] == 50:
                break
            await asyncio.sleep(0.1)
        self.assertEqual(sess.user["level"], 50)

    async def test_single_pass_returns_count(self):
        c = await self.login("alice")
        await self.to_main(c)
        self.assertEqual(await self.server.check_accounts(), 0)
        self.db.update_user(self.alice, locked=1)
        self.assertEqual(await self.server.check_accounts(), 1)
        await self.closed(c)


for _cls in (FolderFlowTests,):
    for _name in [n for n in dir(test_phase2.Phase2Tests) if n.startswith("test_")]:
        setattr(_cls, _name, None)

for _name in [n for n in vars(FolderFlowTests) if n.startswith("test_")]:             # Flow-Tests nicht doppelt laufen lassen
    setattr(SysopFolderMenuTests, _name, None)
    setattr(AccountWatchTests, _name, None)

if __name__ == "__main__":
    unittest.main()
