"""Menüs: mehrere Aktionen pro Punkt, Auto-Ausführung beim Betreten, Gosub/Return, Tiefenbremse, Start-Menü, Menü-Prüfung."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import menus as menus_mod
from phosphor.config import Config
from phosphor.db import MIGRATIONS, Database
from phosphor.gui_admin import Data
from phosphor.menus import ACTIONS, MAX_CHAIN, check_menus, specs
from phosphor.theme import Theme
import test_phase2
from test_phase2 import ENTER

LANG = {"tm.main": "Test Main", "tm.sub": "Test Sub", "tm.entry": "Test Entry", "tm.loop": "Test Loop", "tm.start": "Test Start",
        "tm.i": "item"}


def setUpModule():
    async def tmark(s, arg):
        s.server.marks.append(arg)

    async def tstop(s, arg):
        s.server.marks.append("stop")
        return "back"
    ACTIONS["tmark"], ACTIONS["tstop"] = tmark, tstop


def tearDownModule():
    ACTIONS.pop("tmark", None)
    ACTIONS.pop("tstop", None)


def item(key, action=None, **kw):
    d = {"key": key, "text": "tm.i"}
    if action is not None:
        d["action"] = action
    d.update(kw)
    return d


QUIT = item("Q", "logout")
BACK = item("B", "back")


class PureTests(unittest.TestCase):
    def test_mystic_codes_and_catalog(self):
        from phosphor import menu_catalog, session  # noqa: F401
        from phosphor.menus import MYSTIC, canon
        self.assertEqual((canon("GO"), canon("go"), canon("FA"), canon("MN"), canon("msg_areas"), canon("nix")), ("goto", "goto", "file_areas", "msg_newscan", "msg_areas", "nix"))
        self.assertEqual({k: v for k, v in MYSTIC.items() if v not in ACTIONS}, {})        # jedes Kürzel zeigt auf eine echte Aktion
        self.assertEqual([a for a in ACTIONS if a not in menu_catalog.CATALOG and not a.startswith("t")], [])   # kein Eintrag vergessen
        names = [e["name"] for e in menu_catalog.entries()]
        self.assertIn("door", names)
        self.assertEqual([e["mystic"] for e in menu_catalog.entries() if e["name"] == "goto"], [["GO"]])
        menus = {"main": {"items": [{"key": "A", "text": "x", "action": "GO:sub"}, {"key": "B", "text": "x", "action": "GO:weg"}, {"key": "C", "text": "x", "action": "ZZ"}]},
                 "sub": {"items": [{"key": "Q", "text": "x", "action": "GR"}]}}
        problems = check_menus(menus, {"en": {"x": "x"}})
        self.assertTrue(any("weg" in p for p in problems))
        self.assertTrue(any("ZZ" in p for p in problems))
        self.assertFalse(any("„GO“" in p or "„GR“" in p for p in problems))

    def test_doors_in_a_menu_get_their_places_in_the_picture(self):
        from phosphor import doors as doors_mod
        menu = {"items": [item("Q", "back")], "doors": {"x": [4, 42], "y": 5, "rows": 2, "width": 30}}
        listed = [{"key": "a", "name": "Alpha"}, {"key": "B", "name": "Beta"}, {"key": "Q", "name": "Quatsch"},
                  {"key": "C", "name": "Gamma"}, {"key": "D", "name": "Eigene Stelle", "x": 10, "y": 20, "width": 12},
                  {"key": "E", "name": "Kein Platz mehr"}]
        real = doors_mod.listed_doors
        doors_mod.listed_doors = lambda s: listed
        try:
            class Sess:
                level = 50
                user = None
            got = menus_mod._visible(Sess(), menu)
        finally:
            doors_mod.listed_doors = real
        by = {i["key"]: i for i in got}
        self.assertEqual([i["key"] for i in got], ["A", "B", "C", "D", "E", "Q"])   # Spiele zuerst, dann die festen Punkte
        self.assertEqual(sorted(by), ["A", "B", "C", "D", "E", "Q"])                 # das Spiel mit Taste Q weicht dem festen Punkt
        self.assertEqual(by["Q"]["action"], "back")
        self.assertEqual([(by[k]["x"], by[k]["y"]) for k in "ABC"], [(4, 5), (4, 6), (42, 5)])
        self.assertEqual((by["D"]["x"], by["D"]["y"], by["D"]["width"]), (10, 20, 12))
        self.assertEqual((by["A"]["action"], by["A"]["width"]), ("door:A", 30))
        self.assertEqual(by["A"]["keyfg"], "|12")                                    # Taste rot wie in der alten Spieleliste
        self.assertNotIn("x", by["E"])                                                # mehr Spiele als Plätze: in der Liste, nicht im Bild
        self.assertIsNone(menus_mod.door_layout({"items": []}))
        self.assertEqual(menus_mod.door_layout({"doors": True}), {"x": [4], "y": 5, "rows": 5, "width": 34})
        self.assertEqual(menus_mod.door_layout({"doors": {"x": [0, "a", 7], "rows": 0}})["x"], [7])
        self.assertTrue(any("doors" in p for p in check_menus({"main": {"title": "t", "items": [item("Q", "back")], "doors": "ja"}}, {"en": {"t": "t", "tm.i": "i"}})))

    def test_default_theme_has_a_doors_menu(self):
        theme = Theme(Path(tempfile.mkdtemp()), "default")
        menu = theme.menus()["doors"]
        self.assertTrue(menus_mod.door_layout(menu) and menu["screen"] == "doors_menu")
        self.assertEqual(check_menus(theme.menus(), {l: theme._lang[l] for l in theme.languages}), [])

    def test_specs(self):
        self.assertEqual(specs("a;b:x,y; ;c"), ["a", "b:x,y", "c"])
        self.assertEqual(specs(["a", " b ", "", 5, "c;d"]), ["a", "b", "c;d"])
        self.assertEqual(specs(None), [])
        self.assertEqual(specs(""), [])
        self.assertEqual(len(specs(";".join("x" * 1 for _ in range(50)))), MAX_CHAIN)

    def test_default_theme_has_no_problems_in_both_languages(self):
        from phosphor import session  # noqa: F401  (registriert die Aktionen)
        theme = Theme(Path(tempfile.gettempdir()) / "nirgends", "default")
        self.assertEqual(check_menus(theme.menus(), {l: theme._lang[l] for l in ("de", "en")}), [])

    def test_check_menus_finds_mistakes(self):
        tables = {"en": dict(LANG)}
        good = {"main": {"title": "tm.main", "items": [item("Q", "logout")]}}
        self.assertEqual(check_menus(good, tables), [])
        self.assertEqual(check_menus({"x": {}}, tables), ["Das Menü „main“ fehlt."])
        bad = {"main": {"title": "tm.zzz", "on_enter": "nixda", "items": [
            item("A", "doesnotexist"), item("a", "back"), item("C", "goto:ghost"), item("D", "gosub:main;tmark:x"),
            {"key": "E"}, item("F", "back", text="tm.zzz"), item("G", ["back", "alsonot"])]}, "kaputt": {"title": "tm.main"}}
        text = "\n".join(check_menus(bad, tables))
        for needle in ("Titeltext „tm.zzz“ fehlt in en", "on_enter", "unbekannte Aktion „nixda“", "„doesnotexist“",
                       "Taste „a“ ist schon bei Punkt 1", "Menü „ghost“ gibt es nicht", "„key“ und „action“ nötig",
                       "Text „tm.zzz“ fehlt in en", "unbekannte Aktion „alsonot“", "Menü „kaputt“: „items“ fehlt"):
            self.assertIn(needle, text)
        self.assertNotIn("gosub:main", text)                                                      # gültige Ziele bleiben stumm

    def test_menucheck_cli(self):
        from phosphor import __main__ as cli
        with tempfile.TemporaryDirectory() as d:
            args = type("A", (), {"dir": d})()
            self.assertEqual(cli.cmd_menucheck(args), 0)
            (Path(d) / "themes" / "default").mkdir(parents=True)
            (Path(d) / "themes" / "default" / "menus.json").write_text(json.dumps(
                {"main": {"title": "menu.main.title", "items": [item("Q", "logout"), item("X", "gibtsnicht")]}}), encoding="utf-8")
            self.assertEqual(cli.cmd_menucheck(args), 1)


class DbAndGuiTests(unittest.TestCase):
    def test_migration_13_upgrades_an_existing_database(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "old.db"
            con = sqlite3.connect(str(path), isolation_level=None)
            for sql in MIGRATIONS[:12]:
                con.executescript(sql)
            con.execute("PRAGMA user_version=12")
            con.close()
            db = Database(path)
            try:
                self.assertEqual(db.conn.execute("PRAGMA user_version").fetchone()[0], len(MIGRATIONS))
                u = db.get_user(db.create_user("neu", "h", level=10))
                self.assertEqual(u["start_menu"], "")
                db.update_user(u["id"], start_menu="tm")
                self.assertEqual(db.get_user(u["id"])["start_menu"], "tm")
            finally:
                db.close()

    def test_gui_start_menu(self):
        from test_gui_admin import make_instance
        with tempfile.TemporaryDirectory() as d:
            data = Data(make_instance(d))
            uid = next(u["id"] for u in data.users()["users"] if u["handle"] == "alice")
            data.user_update(uid, start_menu="files")
            self.assertEqual(data.user(uid)["start_menu"], "files")
            data.user_update(uid, start_menu="")
            self.assertEqual(data.user(uid)["start_menu"], "")
            for bad in ("a b", "../x", "x" * 40, "ü"):
                with self.assertRaises(ValueError, msg=bad):
                    data.user_update(uid, start_menu=bad)


class MenuFlowTests(test_phase2.Phase2Tests):
    def install(self, menus):
        d = Path(self.tmp.name) / "themes" / "default"
        (d / "lang").mkdir(parents=True, exist_ok=True)
        (d / "menus.json").write_text(json.dumps(menus), encoding="utf-8")
        (d / "lang" / "en.json").write_text(json.dumps(LANG), encoding="utf-8")
        self.server.theme = Theme(Path(self.tmp.name), "default")
        self.server.marks = []

    async def start(self, handle="alice", first="Test Main"):
        c = await self.login(handle)
        c.send(" ")
        await c.expect(first)
        return c

    async def test_several_actions_in_one_item_run_in_order(self):
        self.install({"main": {"title": "tm.main", "items": [item("A", "tmark:1;tmark:2;tmark:3"),
                                                              item("L", None, actions=["tmark:x", "tmark:y"]), QUIT]}})
        c = await self.start()
        c.send("A")
        await c.expect("Test Main")
        self.assertEqual(self.server.marks, ["1", "2", "3"])
        c.send("L")
        await c.expect("Test Main")
        self.assertEqual(self.server.marks, ["1", "2", "3", "x", "y"])

    async def test_back_in_a_chain_stops_it_and_leaves_the_menu(self):
        self.install({"main": {"title": "tm.main", "items": [item("S", "goto:sub;tmark:after"), QUIT]},
                      "sub": {"title": "tm.sub", "items": [item("X", "tmark:a;tstop;tmark:never"), QUIT]}})
        c = await self.start()
        c.send("S")
        await c.expect("Test Sub")
        c.send("X")
        await c.expect("Test Main")                                   # zurück im Hauptmenü
        await asyncio.sleep(0.2)
        self.assertEqual(self.server.marks, ["a", "stop", "after"])  # „never“ lief nicht, aber die Kette des Aufrufers geht weiter

    async def test_gosub_and_return(self):
        self.install({"main": {"title": "tm.main", "items": [item("G", "gosub:sub"), QUIT]},
                      "sub": {"title": "tm.sub", "items": [item("R", "tmark:r;return"), QUIT]}})
        c = await self.start()
        c.send("G")
        await c.expect("Test Sub")
        c.send("R")
        await c.expect("Test Main")
        self.assertEqual(self.server.marks, ["r"])

    async def test_mystic_codes_work_as_actions(self):
        self.install({"main": {"title": "tm.main", "items": [item("G", "GO:sub"), item("S", "gs:sub"), QUIT]},
                      "sub": {"title": "tm.sub", "items": [item("R", "tmark:r;GR"), QUIT]}})
        c = await self.start()
        c.send("G")
        await c.expect("Test Sub")
        c.send("R")
        await c.expect("Test Main")
        c.send("S")
        await c.expect("Test Sub")
        c.send("R")
        await c.expect("Test Main")
        self.assertEqual(self.server.marks, ["r", "r"])

    async def test_direct_door_with_unknown_key_does_not_break_the_menu(self):
        self.install({"main": {"title": "tm.main", "items": [item("D", "door:NOPE"), QUIT]}})
        c = await self.start()
        c.send("D")
        await asyncio.sleep(0.3)
        c.send(" ")
        await c.expect("Test Main")

    async def test_on_enter_runs_once_per_entry_and_not_on_redraw(self):
        self.install({"main": {"title": "tm.main", "items": [item("S", "goto:entry"), QUIT]},
                      "entry": {"title": "tm.entry", "on_enter": "tmark:in", "items": [item("T", "tmark:t"), BACK]}})
        c = await self.start()
        for round_ in (1, 2):
            c.send("S")
            await c.expect("Test Entry")
            c.send("T")
            await c.expect("Test Entry")                              # Neuzeichnen nach der Aktion
            c.send("?")
            await c.expect("Test Entry")
            c.send("B")
            await c.expect("Test Main")
            self.assertEqual(self.server.marks, ["in", "t"] * round_)

    async def test_on_enter_back_skips_the_menu(self):
        self.install({"main": {"title": "tm.main", "items": [item("S", "goto:gate;tmark:passed"), QUIT]},
                      "gate": {"title": "tm.sub", "on_enter": "tmark:gate;back", "items": [item("X", "tmark:never"), BACK]}})
        c = await self.start()
        c.send("S")
        await c.expect("Test Main")
        await asyncio.sleep(0.2)
        self.assertEqual(self.server.marks, ["gate", "passed"])

    async def test_menu_loops_are_stopped(self):
        self.install({"main": {"title": "tm.main", "items": [item("L", "goto:loop"), QUIT]},
                      "loop": {"title": "tm.loop", "items": [item("L", "goto:loop"), BACK]}})
        c = await self.start()
        c.send("L")
        for _ in range(menus_mod.MAX_DEPTH - 1):                      # Hauptmenü + 15 Schleifenmenüs sind erlaubt
            await c.expect("Test Loop")
            c.send("L")
        await c.expect("nested too deeply")
        await c.expect("press any key")
        c.send(" ")
        for _ in range(menus_mod.MAX_DEPTH + 2):                      # sauber zurück bis zum Hauptmenü
            c.send("B")
        await c.expect("Test Main")
        c.send("Q")
        await c.expect("Thanks for calling")

    async def test_start_menu_per_user_then_config_then_main(self):
        self.install({"main": {"title": "tm.main", "items": [item("S", "goto:start"), QUIT]},
                      "start": {"title": "tm.start", "items": [BACK]},
                      "other": {"title": "tm.sub", "items": [QUIT]}})
        c = await self.start()                                         # Standard: main
        c.send("Q")
        await c.expect("Thanks for calling")
        self.server.config.start_menu = "other"
        c = await self.start("bob", first="Test Sub")                   # Einstellung gilt
        c.send("Q")
        await c.expect("Thanks for calling")
        self.db.update_user(self.alice, start_menu="start")
        c = await self.start("alice", first="Test Start")               # Benutzer schlägt Einstellung
        c.send("B")
        await c.expect("Thanks for calling")                           # `back` im Start-Menü beendet den Anruf wie im Hauptmenü
        self.db.update_user(self.alice, start_menu="gibtsnicht")
        self.server.config.start_menu = "auchnicht"
        c = await self.start("alice", first="Test Main")                # unbekannt: zurück auf main


for _name in [n for n in dir(test_phase2.Phase2Tests) if n.startswith("test_")]:
    setattr(MenuFlowTests, _name, None)

if __name__ == "__main__":
    unittest.main()
