"""Lightbar-Listen mit Scrollen (Bereiche, Nachrichten, Dateien), Menüs mit eigener ANSI-Datei und der Menü-Editor der GUI."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import base64
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import test_gui
from phosphor import gui, listview, menus
from phosphor.config import Config
from phosphor.gui_admin import Data
from phosphor.gui_menus import MenuStore
from phosphor.theme import Theme, read_art
from test_folders import until
from test_phase24 import raw_until
from test_phase5a import Base, ENTER
from test_phase9 import put_file
from test_phosphor import Client

import os
os.environ["PHOSPHOR_NO_UPDATE_CHECK"] = "1"      # Tests fragen nicht bei GitHub nach

BAR = "\x1b[44m"


async def drain(c, secs=0.5):
    """Alles lesen, was die BBS gerade sendet (bis eine kurze Pause eintritt)."""
    while True:
        try:
            data = await asyncio.wait_for(c.r.read(4096), secs)
        except asyncio.TimeoutError:
            return
        if not data:
            return
        c.buf += data.decode("latin-1")


def fake(ansi=True, mode="", height=24, width=80):
    return SimpleNamespace(term=SimpleNamespace(ansi=ansi, height=height, width=width), user={"menu_mode": mode})


# --- Hilfsfunktionen der Liste ------------------------------------------------------------------
class ListHelperTests(unittest.TestCase):
    def test_enabled_needs_ansi_the_lightbar_style_and_room(self):
        self.assertTrue(listview.enabled(fake()))
        self.assertFalse(listview.enabled(fake(ansi=False)))
        self.assertFalse(listview.enabled(fake(mode="hotkeys")))
        self.assertFalse(listview.enabled(fake(mode="line")))
        self.assertFalse(listview.enabled(fake(height=7)))
        self.assertTrue(listview.enabled(fake(height=8)))

    def test_visible_length_ignores_colour_codes(self):
        self.assertEqual(listview.visible_len("|15abc|07"), 3)
        self.assertEqual(listview.visible_len("a|PIb"), 3)               # geschütztes | ist ein Zeichen
        self.assertEqual(listview.visible_len(""), 0)

    def test_bar_uses_one_colour_and_pads(self):
        b = listview.bar("|14 1 |15Name|07", 10)
        self.assertTrue(b.startswith("|17|15"))
        self.assertNotIn("|14", b)
        self.assertEqual(listview.visible_len(b), 10)
        self.assertTrue(b.endswith("|16|07"))

    def test_fit_counts_lines_not_rows(self):
        heights = [1, 3, 3, 1, 1]
        rows = lambda i: ["x"] * heights[i]
        self.assertEqual(listview.fit(5, 0, 5, rows), [(0, 1), (1, 3)])           # 1+3 passt, +3 nicht
        self.assertEqual(listview.fit(5, 1, 2, rows), [(1, 3)])                   # eine Zeile passt immer, auch wenn zu hoch
        self.assertEqual(listview.fit(5, 3, 10, rows), [(3, 1), (4, 1)])
        self.assertEqual(listview.fit(0, 0, 10, rows), [])


# --- Lightbar in der BBS ------------------------------------------------------------------------
class FlowBase(Base):
    async def login(self, handle="alice", term="1"):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send(term)
        await c.expect("Handle")
        c.send(handle + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Main Menu")
        return c

    def make_areas(self, kind, n):
        mk = self.db.create_area if kind == "m" else self.db.create_file_area
        return [mk("a%02d" % i, "Area %02d" % i, "") for i in range(n)]


class AreaListTests(FlowBase):
    async def test_area_list_scrolls_with_the_arrow_keys_and_opens_with_enter(self):
        ids = self.make_areas("m", 40)
        self.db.post_message(ids[3], self.alice, "Hello from three", "Body text", None)
        c = await self.login()
        c.send("MA")
        await drain(c)
        self.assertIn("Area 00", c.buf)
        self.assertNotIn("Area 39", c.buf)                       # passt nicht auf den Bildschirm
        total = len(self.db.areas(10, self.alice))               # die drei Standardbereiche plus 40
        self.assertIn("1/%d" % total, c.buf)
        c.buf = ""
        c.send("\x1b[F")                                         # Ende
        await drain(c)
        self.assertIn("Area 39", c.buf)                          # nach unten gescrollt
        self.assertIn("%d/%d" % (total, total), c.buf)
        c.buf = ""
        c.send("\x1b[H")                                         # Pos1
        row = [a["name"] for a in self.db.areas(10, self.alice)].index("Area 03")
        c.send("\x1b[B" * row)                                   # bis „Area 03“ (davor stehen die Standardbereiche)
        c.send(ENTER)
        await until(c, "Hello from three")                       # liest die erste ungelesene Nachricht des Bereichs
        c.send("Q")
        await until(c, "Area 03")                                # zurück in der Liste, der Balken steht noch da
        c.send("\x1b")                                           # Esc: zurück ins Nachrichtenmenü
        await c.expect("Messages")

    async def test_page_keys_and_number_jump(self):
        self.make_areas("m", 40)
        c = await self.login()
        c.send("MA")
        await drain(c)
        c.buf = ""
        c.send("\x1b[6~")                                        # Bild ab
        await drain(c)
        self.assertNotIn("|1/", c.buf.replace("\x1b[1;30m", "|"))    # der Balken ist weitergesprungen (Zähler nicht mehr 1/…)
        c.send("2")
        c.send("5")
        c.send(ENTER)                                            # „25“ + Enter springt zur Zeile 25 und öffnet sie
        await until(c, "No messages in this area yet")           # der leere Bereich
        c.send("N")

    async def test_folder_rows_open_and_left_goes_up(self):
        fid = self.db.create_folder("m", None, "Technik")
        a = self.db.create_area("kern", "Kernel", "")
        self.db.conn.execute("UPDATE msg_areas SET folder_id=? WHERE id=?", (fid, a))
        self.db.post_message(a, self.alice, "Patch", "Neu", None)
        c = await self.login()
        c.send("MA")
        await until(c, "Technik")
        c.send(ENTER)                                            # Ordner öffnen
        await until(c, "Kernel")
        c.send("\x1b[D")                                         # Pfeil links: eine Ebene höher
        await until(c, "Technik")
        c.send("Q")
        await c.expect("Messages")

    async def test_hotkeys_style_keeps_the_classic_numbered_list(self):
        self.make_areas("m", 5)
        self.db.update_user(self.alice, menu_mode="hotkeys")
        c = await self.login()
        c.send("MA")
        await until(c, "Area number")                            # Eingabezeile wie früher
        c.send(ENTER)
        await c.expect("Messages")

    async def test_plain_ascii_keeps_the_classic_list(self):
        self.make_areas("m", 5)
        c = await self.login(term="3")
        c.send("MA")
        await until(c, "Area number")


class MessageListTests(FlowBase):
    async def test_message_list_scrolls_and_enter_opens_that_message(self):
        area = self.db.create_area("big", "Big", "")
        for i in range(60):
            self.db.post_message(area, self.sysop, "Subject %02d" % i, "Text %02d" % i, None)
        self.db.set_lastread(self.alice, area, 0)
        c = await self.login()
        c.send("MA")
        await until(c, "Big")
        c.send("\x1b[B" * [a["name"] for a in self.db.areas(10, self.alice)].index("Big"))
        c.send(ENTER)
        await until(c, "Subject 00")
        c.send("L")                                              # Nachrichtenliste
        await until(c, "Subject 00")
        c.send("\x1b[F")                                         # Ende
        await asyncio.sleep(0.4)
        c.send(ENTER)
        await until(c, "Text 59")                                # öffnet die letzte Nachricht
        c.send("Q")


class FileListTests(FlowBase):
    def files(self, n=30):
        return [put_file(self, self.db, 1, "file%02d.txt" % i, b"data%d" % i, self.sysop) for i in range(n)]

    async def open_files(self, c):
        c.send("FA")
        await until(c, "General Files")
        c.send(ENTER)                                            # Bereich öffnen
        await until(c, "file00.txt")

    async def test_space_marks_and_a_queues_all_marked(self):
        ids = self.files()
        c = await self.login()
        await self.open_files(c)
        c.send(" ")                                              # file00 markieren, Balken wandert weiter
        c.send(" ")
        c.send("\x1b[B")
        c.send(" ")                                              # file03
        await until(c, "*")
        c.send("A")
        await until(c, "3 file(s) added")
        c.send(" ")
        await asyncio.sleep(0.3)
        queue = self.server.nodes[1].dl_queue
        self.assertEqual(sorted(queue), sorted([ids[0], ids[1], ids[3]]))

    async def test_without_marks_the_line_under_the_bar_is_used(self):
        ids = self.files()
        c = await self.login()
        await self.open_files(c)
        c.send("\x1b[B\x1b[B")                                   # file02
        c.send("A")
        await until(c, "1 file(s) added")
        c.send(" ")
        await asyncio.sleep(0.3)
        self.assertEqual(self.server.nodes[1].dl_queue, [ids[2]])

    async def test_enter_shows_the_info_page(self):
        self.files()
        c = await self.login()
        await self.open_files(c)
        c.send("\x1b[B")
        c.send(ENTER)
        shown = await until(c, "Downloads:")
        self.assertIn("file01.txt", shown)
        c.send("Q")                                              # beliebige Taste: zurück zur Liste
        await until(c, "file01.txt")

    async def test_long_file_list_scrolls(self):
        self.files(60)
        c = await self.login()
        await self.open_files(c)
        self.assertNotIn("file59.txt", c.buf)
        c.send("\x1b[F")
        await asyncio.sleep(0.5)
        while True:
            try:
                data = await asyncio.wait_for(c.r.read(4096), 0.5)
            except asyncio.TimeoutError:
                break
            c.buf += data.decode("latin-1")
        self.assertIn("file59.txt", c.buf)

    async def test_sysop_can_kill_the_marked_files(self):
        ids = self.files(5)
        c = await self.login("sysop")
        await self.open_files(c)
        c.send(" ")
        c.send(" ")                                              # file00 und file01
        c.send("K")
        await until(c, "?")
        c.send("Y")
        await until(c, "deleted")
        await asyncio.sleep(0.3)
        left = [f["name"] for f in self.db.list_files(1)]
        self.assertEqual(left, ["file02.txt", "file03.txt", "file04.txt"])

    async def test_normal_users_cannot_kill(self):
        self.files(3)
        c = await self.login()
        await self.open_files(c)
        c.send("K")
        await asyncio.sleep(0.4)
        self.assertEqual(len(self.db.list_files(1)), 3)

    async def test_master_and_search_lists_use_the_lightbar_too(self):
        self.files(30)
        c = await self.login()
        c.send("FM")
        await until(c, "Sort")
        c.send("N")
        await until(c, "file00.txt")
        c.send("\x1b[B")
        c.send("Q")
        await until(c, "Files")


# --- Menüs mit eigener ANSI-Datei ---------------------------------------------------------------
class ArtTests(unittest.TestCase):
    def test_classic_cp437_and_utf8_files_are_read(self):
        self.assertEqual(read_art("╔═╗ äö".encode("utf-8")), "╔═╗ äö")
        self.assertEqual(read_art(b"\xc9\xcd\xbb"), "╔═╗")                       # CP437
        self.assertEqual(read_art(b"abc\x1a" + b"SAUCE00" + b"x" * 100), "abc")   # SAUCE-Block ab Strg-Z

    def item(self, x, y, key="A"):
        return {"key": key, "x": x, "y": y}

    def test_arrows_choose_the_nearest_item_in_that_direction(self):
        items = [self.item(5, 3, "A"), self.item(5, 5, "B"), self.item(30, 5, "C"), self.item(5, 8, "D"), {"key": "E"}]
        n = menus._neighbour
        self.assertEqual(n(items, 0, "DOWN"), 1)
        self.assertEqual(n(items, 1, "DOWN"), 3)
        self.assertEqual(n(items, 1, "RIGHT"), 2)                                 # gleiche Zeile
        self.assertEqual(n(items, 2, "LEFT"), 1)
        self.assertEqual(n(items, 1, "UP"), 0)
        self.assertEqual(n(items, 0, "UP"), 3)                                    # oben angekommen: unten weiter
        self.assertEqual(n(items, 3, "DOWN"), 0)
        self.assertEqual(n(items, 2, "RIGHT"), 1)                                 # rechts am Rand: links weiter (gleiche Zeile)
        self.assertEqual(n([self.item(1, 1)], 0, "DOWN"), 0)                      # einziger Punkt bleibt
        self.assertEqual(n([self.item(1, 1), {"key": "X"}], 0, "UP"), 0)          # Punkte ohne Lage zählen nicht

    def test_position_validation(self):
        self.assertEqual(menus._pos({"x": 3, "y": 4}), (3, 4))
        for bad in ({}, {"x": 3}, {"x": 0, "y": 1}, {"x": "3", "y": 4}, {"x": True, "y": 1}, {"x": 1, "y": -2}):
            self.assertIsNone(menus._pos(bad), bad)

    def test_check_menus_reports_bad_screen_settings(self):
        text = {"en": {"t": "T", "i": "I"}}

        def check(menu):
            return menus.check_menus({"main": {"title": "t", "items": [{"key": "A", "text": "i", "action": "back"}]},
                                      "m2": menu}, text)
        ok = {"title": "t", "screen": "bild", "prompt_y": 20, "items": [
            {"key": "A", "text": "i", "action": "back", "x": 3, "y": 4, "width": 10, "fg": "|07", "hl": "|17|15"}]}
        from phosphor import session  # noqa: F401
        self.assertEqual(check(ok), [])
        for field, value in (("screen", "../x"), ("prompt_y", 0), ("prompt_y", "a")):
            bad = dict(ok, **{field: value})
            self.assertTrue(check(bad), (field, value))
        for patch in ({"x": 0}, {"y": 300}, {"width": 0}, {"fg": "rot"}, {"hl": "|1"}, {"y": None}):
            item = dict(ok["items"][0], **patch)
            self.assertTrue(check(dict(ok, items=[item])), patch)


class ArtMenuFlowTests(Base):
    ART = "\x1b[2J\x1b[HART-SCREEN-MARKER\n\n   Messages\n\n   Log off\n"

    def prepare(self):
        theme = self.base / "themes" / "default"
        (theme / "screens").mkdir(parents=True)
        (theme / "screens" / "mainart.ans").write_text(self.ART, encoding="utf-8")
        main = {"title": "menu.main.title", "screen": "mainart", "prompt_y": 20, "items": [
            {"key": "M", "text": "menu.main.messages", "action": "goto:messages", "x": 4, "y": 5, "width": 12},
            {"key": "Q", "text": "menu.main.logout", "action": "logout", "x": 4, "y": 7, "width": 12, "hl": "|19|14"},
            {"key": "W", "text": "menu.main.who", "action": "who"}]}
        (theme / "menus.json").write_text(json.dumps({"main": main}), encoding="utf-8")

    async def login(self, term="1", mode=None):
        if mode is not None:
            self.db.update_user(self.alice, menu_mode=mode)
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send(term)
        await c.expect("Handle")
        c.send("alice" + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)
        await c.expect("press any key")
        c.send(" ")
        return c

    async def test_the_art_file_is_the_whole_screen_with_a_highlighted_first_item(self):
        c = await self.login()
        shown = await raw_until(c, "\x1b[5;4H")                     # erster Punkt an seiner Stelle
        self.assertIn("ART-SCREEN-MARKER", shown)
        self.assertNotIn("Arrow keys", shown)                        # keine eigene Liste
        rest = await raw_until(c, "Messages")
        self.assertIn(BAR, rest)                                     # als Balken gemalt

    async def test_arrows_move_the_bar_and_enter_runs_the_item(self):
        c = await self.login()
        await raw_until(c, "ART-SCREEN-MARKER")
        await raw_until(c, "\x1b[5;4H")
        c.send("\x1b[B")                                             # Pfeil unten: zweiter Punkt
        await raw_until(c, "\x1b[5;4H")                              # erster wird normal gemalt
        text = await raw_until(c, "\x1b[7;4H")
        self.assertNotIn(BAR, text)                                  # der alte Punkt ohne Balken
        rest = await raw_until(c, "Log off")
        self.assertIn("\x1b[46m", rest)                              # eigene Balkenfarbe |19 (Cyan statt des blauen Standardbalkens)
        c.send(ENTER)
        await c.expect("Thanks for calling")

    async def test_hotkeys_work_also_for_items_without_position(self):
        c = await self.login()
        await raw_until(c, "ART-SCREEN-MARKER")
        c.send("W")
        await until(c, "Node Handle")                                # Tabellenkopf von „Who's online“

    async def test_enter_on_a_menu_without_positions_does_nothing(self):
        theme = self.base / "themes" / "default"
        main = json.loads((theme / "menus.json").read_text())["main"]
        for i in main["items"]:
            i.pop("x", None), i.pop("y", None)
        (theme / "menus.json").write_text(json.dumps({"main": main}), encoding="utf-8")
        self.server.theme = Theme(self.base, "default")
        c = await self.login()
        await raw_until(c, "ART-SCREEN-MARKER")
        c.send(ENTER)
        await asyncio.sleep(0.4)
        self.assertEqual(len(self.server.nodes), 1)                  # nichts ausgelöst, noch angemeldet

    async def test_a_plain_ascii_terminal_gets_the_normal_list(self):
        c = await self.login(term="3")
        shown = await until(c, "Log off")
        self.assertNotIn("ART-SCREEN-MARKER", shown)
        self.assertIn("[M]", shown)

    async def test_hotkeys_only_style_shows_the_art_without_a_bar(self):
        c = await self.login(mode="hotkeys")
        shown = await raw_until(c, "ART-SCREEN-MARKER")
        self.assertIn("ART", shown + "ART")
        await asyncio.sleep(0.4)
        while True:
            try:
                data = await asyncio.wait_for(c.r.read(4096), 0.4)
            except asyncio.TimeoutError:
                break
            c.buf += data.decode("latin-1")
        self.assertNotIn(BAR, c.buf)

    async def test_missing_art_file_falls_back_to_the_list(self):
        os.remove(self.base / "themes" / "default" / "screens" / "mainart.ans")
        c = await self.login()
        shown = await until(c, "Log off")
        self.assertIn("[M]", shown)


# --- Menü-Editor (Backend) ----------------------------------------------------------------------
def make_instance(tmp):
    base = Path(tmp) / "inst"
    code, out = gui.run_cli(base, ["init", "--dir", str(base), "--name", "T", "--sysop", "Chef"],
                            {"PHOSPHOR_SYSOP_PASSWORD": "geheim1234"})
    assert code == 0, out
    return base


def item(key, de, en, actions="back", **kw):
    return dict({"key": key, "text": {"de": de, "en": en}, "actions": actions}, **kw)


class DoorsArtTests(Base):
    """Die Spieleliste ist ein Menü: mit eigenem Bild stehen die Spiele an den Plätzen, mit mehr Spielen als Plätzen gibt es die Liste."""
    login = ArtMenuFlowTests.login

    def prepare(self):
        theme = self.base / "themes" / "default"
        (theme / "screens").mkdir(parents=True)
        (theme / "screens" / "doors_menu.ans").write_text("\x1b[2J\x1b[HDOORS-ART-MARKER\n", encoding="utf-8")
        (self.base / "config").mkdir(parents=True, exist_ok=True)
        (self.base / "config" / "doors.json").write_text(json.dumps([
            {"key": "A", "name": "Alpha", "level": 10, "command": ["x"]}, {"key": "B", "name": "Beta", "level": 10, "command": ["x"]}]))

    async def test_games_stand_at_their_places_in_the_picture(self):
        c = await self.login()
        c.send("G")
        shown = await raw_until(c, "\x1b[6;4H")                     # zweites Spiel: Spalte 4, Zeile 6
        self.assertIn("DOORS-ART-MARKER", shown)
        self.assertIn("\x1b[5;4H", shown)                             # erstes Spiel: Spalte 4, Zeile 5
        rest = await raw_until(c, "Beta")
        self.assertIn("[B]", rest)
        c.send("Q")                                                  # der feste Punkt „Zurück“
        await until(c, "Main Menu")

    async def test_more_games_than_places_show_the_plain_list(self):
        many = [{"key": k, "name": "Spiel " + k, "level": 10, "command": ["x"]} for k in "ABCDEFGHIJK"]
        (self.base / "config" / "doors.json").write_text(json.dumps(many))
        c = await self.login()
        c.send("G")
        await until(c, "Spiel K")
        self.assertNotIn("DOORS-ART-MARKER", c.buf)


class MenuStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = make_instance(self.tmp.name)
        self.log = []
        self.store = MenuStore(self.base, self.log.append)

    def tearDown(self):
        self.tmp.cleanup()

    def save(self, mid="spiele", **kw):
        args = dict(id=mid, is_new=True, title={"de": "Spiele", "en": "Games"},
                    items=[item("A", "Zurück", "Back"), item("R", "Regeln", "Rules", "show:rules")])
        args.update(kw)
        return self.store.menu_save(**args)

    def fails(self, text, **kw):
        with self.assertRaises(ValueError) as cm:
            self.save(**kw)
        self.assertIn(text, str(cm.exception))

    def test_lists_the_built_in_menus(self):
        data = self.store.menus()
        self.assertEqual([m["id"] for m in data["menus"]], ["doors", "edit", "files", "main", "messages", "profile", "sysop"])
        self.assertTrue(all(m["source"] == "builtin" for m in data["menus"]))
        self.assertEqual(data["languages"], ["de", "en"])
        self.assertIn("goto", data["actions"])
        main = self.store.menu("main")
        self.assertEqual(main["title"], {"de": "Hauptmenü", "en": "Main Menu"})
        self.assertEqual(main["items"][0]["actions"], "goto:messages")
        with self.assertRaises(ValueError):
            self.store.menu("gibtsnicht")

    def test_the_doors_menu_is_editable_and_keeps_its_layout(self):
        d = self.store.menu("doors")
        self.assertEqual((d["screen"], d["doors"]), ("doors_menu", {"on": True, "x": "4,42", "y": 5, "rows": 5, "width": 34}))
        items = [{k: i[k] for k in ("key", "text_key", "text", "actions")} for i in d["items"]]
        def save(**kw):
            return self.store.menu_save(id="doors", title=d["title"], title_key=d["title_key"], items=items, screen="doors_menu", **kw)
        save()                                                            # ohne Angabe: Aufstellung bleibt
        self.assertEqual(Theme(self.base, "default").menus()["doors"]["doors"]["x"], [4, 42])
        save(doors={"on": True, "x": "3, 40", "y": "6", "rows": "4", "width": "30"})
        self.assertEqual(Theme(self.base, "default").menus()["doors"]["doors"], {"x": [3, 40], "y": 6, "rows": 4, "width": 30})
        self.assertEqual(self.store.menu("doors")["doors"]["x"], "3,40")
        with self.assertRaises(ValueError):
            save(doors={"on": True, "x": "zwei"})
        save(doors={"on": False})                                         # ausgeschaltet: das Menü bleibt eine feste Liste
        self.assertNotIn("doors", Theme(self.base, "default").menus()["doors"])
        self.assertFalse(self.store.menu("doors")["doors"]["on"])

    def test_the_editor_gets_the_games_to_insert_as_single_items(self):
        (self.base / "config").mkdir(exist_ok=True)
        (self.base / "config" / "doors.json").write_text(json.dumps([
            {"key": "g", "name": "Zahlenraten", "level": 10, "command": ["x"]}, {"key": "S", "name": "Geheim", "level": 200, "hidden": True, "command": ["x"]},
            {"key": "L", "name": "Lord", "acs": "g:vips", "command": ["x"]}]))
        self.assertEqual(self.store.menus()["games"], [{"key": "G", "name": "Zahlenraten", "level": 10, "acs": ""},
                                                       {"key": "L", "name": "Lord", "level": 0, "acs": "g:vips"}])    # ausgeblendete fehlen

    def test_create_a_custom_menu_and_use_it(self):
        r = self.save()
        self.assertTrue(r["ok"])
        theme = Theme(self.base, "default")
        self.assertEqual(theme.t("de", theme.menus()["spiele"]["title"]), "Spiele")
        self.assertEqual(theme.t("en", theme.menus()["spiele"]["items"][1]["text"]), "Rules")
        self.assertEqual([m["source"] for m in self.store.menus()["menus"] if m["id"] == "spiele"], ["custom"])
        again = self.store.menu("spiele")
        self.assertEqual([i["key"] for i in again["items"]], ["A", "R"])
        self.assertIn("saved menu spiele", self.log[-1])
        from phosphor import session  # noqa: F401
        self.assertEqual(menus.check_menus(theme.menus(), {l: theme._lang[l] for l in ("de", "en")}), [])

    def test_changing_a_built_in_menu_keeps_unchanged_text_keys(self):
        main = self.store.menu("main")
        items = [dict(i, text=i["text"]) for i in main["items"]]
        items.insert(1, item("X", "Spiele", "Games", "goto:spiele"))
        self.save()
        self.store.menu_save(id="main", is_new=False, title=main["title"], title_key=main["title_key"], items=items)
        own = json.loads((self.base / "themes" / "default" / "menus.json").read_text())
        self.assertEqual(own["main"]["items"][0]["text"], "menu.main.messages")         # unverändert: alter Schlüssel
        self.assertEqual(own["main"]["items"][1]["text"], "custom.main.item88")
        self.assertEqual(own["main"]["title"], "menu.main.title")
        self.assertEqual([m["source"] for m in self.store.menus()["menus"] if m["id"] == "main"], ["changed"])
        # Zurücksetzen stellt das eingebaute Menü wieder her
        with self.assertRaises(ValueError):
            self.store.menu_delete("spiele")                                             # main verweist darauf
        self.store.menu_delete("main")
        self.assertEqual(self.store.menu("main")["source"], "builtin")
        self.assertEqual(len(self.store.menu("main")["items"]), len(main["items"]))

    def test_texts_end_up_in_the_instance_language_files_and_a_backup_is_kept(self):
        self.save()
        de = json.loads((self.base / "themes" / "default" / "lang" / "de.json").read_text())
        self.assertEqual(de["custom.spiele.title"], "Spiele")
        self.save(is_new=False, title={"de": "Spiele 2", "en": "Games 2"})
        self.assertTrue((self.base / "themes" / "default" / "menus.json.bak").exists())
        de = json.loads((self.base / "themes" / "default" / "lang" / "de.json").read_text())
        self.assertEqual(de["custom.spiele.title"], "Spiele 2")

    def test_validation(self):
        self.fails("Kennung", id="Spiele")
        self.fails("Kennung", id="1abc")
        self.fails("Kennung", id="a" * 25)
        self.fails("schon", id="main")
        self.fails("Aktion", items=[item("A", "x", "x", "gibtsnicht")])
        self.fails("Aktion", items=[item("A", "x", "x", "back;../evil")])
        self.fails("vergeben", items=[item("A", "x", "x"), item("a", "y", "y")])
        self.fails("Taste", items=[item("AB", "x", "x")])
        self.fails("Taste", items=[item(" ", "x", "x")])
        self.fails("Aktion fehlt", items=[item("A", "x", "x", "")])
        self.fails("mindestens", items=[])
        self.fails("Zugriffs-Ausdruck", items=[item("A", "x", "x", acs="s1 &&& g:")])
        self.fails("x und y", items=[item("A", "x", "x", x=3)])
        self.fails("zwischen", items=[item("A", "x", "x", x=0, y=3)])
        self.fails("Stufe", items=[item("A", "x", "x", level=999)])
        self.fails("Farbcodes", items=[item("A", "x", "x", fg="rot")])
        self.fails("Steuerzeichen", items=[item("A", "x\x1b[2J", "x")])
        self.fails("zu lang", items=[item("A", "x" * 81, "x")])
        self.fails("fehlt", items=[item("A", "", "x")])
        self.fails("Höchstens", items=[item(chr(65 + i), "x", "x") for i in range(26)] + [item(chr(97 + i), "x", "x") for i in range(26)])
        self.fails("ANSI-Datei", screen="../x")
        self.fails("Eingabezeile", prompt_y=999)
        self.fails("Beim Betreten", on_enter="nix")
        self.fails("Probleme", items=[item("A", "x", "x", "goto:gibtsnicht")])       # Zielmenü gibt es nicht
        self.assertFalse((self.base / "themes" / "default" / "menus.json").exists())  # nichts wurde geschrieben

    def test_valid_extras(self):
        r = self.save(items=[item("A", "Eins", "One", "show:rules;back", x=4, y=6, width=12, fg="|07", hl="|17|15", level=10, acs="g:vips"),
                             item("B", "Zwei", "Two", x=4, y=8)], screen="spielebild", prompt_y=22, on_enter="show:rules,nopause")
        self.assertTrue(r["ok"])
        m = json.loads((self.base / "themes" / "default" / "menus.json").read_text())["spiele"]
        self.assertEqual((m["screen"], m["prompt_y"], m["on_enter"]), ("spielebild", 22, "show:rules,nopause"))
        self.assertEqual(m["items"][0]["actions"], ["show:rules", "back"])
        self.assertEqual((m["items"][0]["x"], m["items"][0]["width"], m["items"][0]["level"], m["items"][0]["acs"]), (4, 12, 10, "g:vips"))

    def test_delete_rules(self):
        with self.assertRaises(ValueError):
            self.store.menu_delete("main")                                              # eingebaut und ungeändert
        self.save()
        self.save("zwei", items=[item("A", "Zu", "To", "goto:spiele")])
        with self.assertRaises(ValueError) as cm:
            self.store.menu_delete("spiele")                                            # „zwei“ braucht es
        self.assertIn("gebraucht", str(cm.exception))
        self.store.menu_delete("zwei")
        self.assertTrue(self.store.menu_delete("spiele")["ok"])
        self.assertNotIn("spiele", Theme(self.base, "default").menus())

    def test_broken_menus_file_is_not_overwritten(self):
        d = self.base / "themes" / "default"
        d.mkdir(parents=True)
        (d / "menus.json").write_text("{kaputt", encoding="utf-8")
        with self.assertRaises(ValueError) as cm:
            self.save()
        self.assertIn("reparieren", str(cm.exception))
        self.assertEqual((d / "menus.json").read_text(), "{kaputt")                       # die Datei bleibt, wie sie war

    def test_screens(self):
        self.assertEqual(self.store.screens()["screens"], [])
        self.assertIn("welcome.de.ans", self.store.screens()["builtin"])
        r = self.store.screen_save("bild.ans", text="|CL|11Hallo ä")
        self.assertTrue(r["ok"])
        self.assertEqual(self.store.screen_get("bild.ans")["text"], "|CL|11Hallo ä")
        raw = b"\xc9\xcd\xbb\x1b[31m\xff"
        self.store.screen_save("klassisch.de.w132.ans", data=base64.b64encode(raw).decode())
        self.assertEqual((self.base / "themes" / "default" / "screens" / "klassisch.de.w132.ans").read_bytes(), raw)   # unverändert
        self.assertEqual(self.store.screen_get("klassisch.de.w132.ans")["text"], "╔═╗\x1b[31m\xa0")                       # CP437: 0xFF ist das geschützte Leerzeichen
        self.assertEqual([s["name"] for s in self.store.screens()["screens"]], ["bild.ans", "klassisch.de.w132.ans"])
        self.store.screen_save("bild.ans", text="neu")
        self.assertTrue((self.base / "themes" / "default" / "screens" / "bild.ans.bak").exists())
        self.assertEqual([s["name"] for s in self.store.screens()["screens"]], ["bild.ans", "klassisch.de.w132.ans"])   # .bak zählt nicht
        self.assertTrue(self.store.screen_delete("bild.ans")["ok"])
        with self.assertRaises(ValueError):
            self.store.screen_get("bild.ans")

    def test_screen_names_and_sizes_are_checked(self):
        for bad in ("../x.ans", "a/b.ans", "x", "x.txt", ".ans", "-x.ans", "x.ans/", "a" * 60 + ".ans", "x y.ans", "x.DE.ans", "..", "x\x00.ans", ""):
            with self.assertRaises(ValueError, msg=bad):
                self.store.screen_save(bad, text="x")
            with self.assertRaises(ValueError, msg=bad):
                self.store.screen_get(bad)
        with self.assertRaises(ValueError):
            self.store.screen_save("x.ans", text="a" * 70000)
        with self.assertRaises(ValueError):
            self.store.screen_save("x.ans", data=base64.b64encode(b"a" * 70000).decode())
        with self.assertRaises(ValueError):
            self.store.screen_save("x.ans", data="!!!nicht base64")
        with self.assertRaises(ValueError):
            self.store.screen_save("x.ans", text="")
        with self.assertRaises(ValueError):
            self.store.screen_save("x.ans")                                            # weder Text noch Daten
        with self.assertRaises(ValueError):
            self.store.screen_save("x.ans", text="a", data="YQ==")                     # beides

    def test_a_symlink_is_never_followed_or_overwritten(self):
        d = self.base / "themes" / "default" / "screens"
        d.mkdir(parents=True)
        secret = Path(self.tmp.name) / "geheim.txt"
        secret.write_text("geheim")
        os.symlink(str(secret), str(d / "link.ans"))
        with self.assertRaises(ValueError):
            self.store.screen_get("link.ans")
        with self.assertRaises(ValueError):
            self.store.screen_save("link.ans", text="x")
        self.assertEqual(secret.read_text(), "geheim")
        self.assertEqual(self.store.screens()["screens"], [])


class MenuHttpTests(unittest.TestCase):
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

    def call(self, path, body=None):
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"X-Token": self.token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_menus_over_http(self):
        code, data = self.call("/api/q/menus")
        self.assertEqual(code, 200)
        self.assertEqual(data["theme"], "default")
        code, main = self.call("/api/q/menu?mid=main")                                  # nicht „id“: das würde zur Zahl
        self.assertEqual((code, main["id"]), (200, "main"))
        self.assertEqual(self.call("/api/q/menu?mid=gibtsnicht")[0], 400)
        code, r = self.call("/api/op/menu_save", {"id": "http", "is_new": True, "title": {"de": "H", "en": "H"},
                                                  "items": [item("A", "A", "A")]})
        self.assertEqual((code, r["ok"]), (200, True))
        code, r = self.call("/api/op/menu_save", {"id": "bad", "is_new": True, "title": {"de": "H", "en": "H"}, "items": []})
        self.assertEqual(code, 400)
        self.assertIn("mindestens", r["error"])
        self.assertEqual(self.call("/api/op/menu_save", {"id": "x", "dazu": 1})[0], 400)      # unbekanntes Feld
        code, r = self.call("/api/op/screen_save", {"name": "h.ans", "text": "hallo"})
        self.assertEqual((code, r["ok"]), (200, True))
        self.assertEqual(self.call("/api/q/screen_get?name=h.ans")[1]["text"], "hallo")
        self.assertEqual(self.call("/api/op/screen_delete", {"name": "h.ans"})[0], 200)
        self.assertEqual(self.call("/api/op/menu_delete", {"id": "http"})[0], 200)
        self.assertEqual(self.call("/api/q/menus", None)[0], 200)

    def test_page_has_the_editor(self):
        html = (Path(__file__).resolve().parent.parent / "phosphor" / "gui_static" / "index.html").read_text(encoding="utf-8")
        for needle in ('["menus","Menüs"]', "viewMenus", "openMenu", "/api/q/menu?mid=", "menu_save", "screen_save", "+ Datei hochladen"):
            self.assertIn(needle, html)

    def test_writes_need_the_token(self):
        req = urllib.request.Request(self.url + "/api/op/menu_save", data=b"{}", headers={"Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req, timeout=10)
        self.assertEqual(cm.exception.code, 401)


class EditorMenuServedTests(Base):
    """Ein mit dem Editor angelegtes Menü läuft in der echten BBS."""

    def prepare(self):
        Config(theme="default").save(self.base / "config" / "bbs.json")
        store = MenuStore(self.base)
        store.menu_save(id="spiele", is_new=True, title={"de": "Spiele-Ecke", "en": "Game Corner"},
                        items=[item("Z", "Zurück", "Back"), item("R", "Regeln", "Show rules", "show:rules")])
        main = store.menu("main")
        items = main["items"][:]
        items.insert(2, item("X", "Spiele", "Games", "goto:spiele"))
        store.menu_save(id="main", is_new=False, title=main["title"], title_key=main["title_key"], items=items)

    async def test_the_new_menu_is_reachable_and_works(self):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send("3")
        await c.expect("Handle")
        c.send("alice" + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Games")                                 # neuer Punkt im Hauptmenü
        c.send("X")
        await c.expect("Game Corner")
        c.send("R")
        await c.expect("rules")                                 # eingebauter Regeltext
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Game Corner")
        c.send("Z")
        await c.expect("Main Menu")


if __name__ == "__main__":
    unittest.main()
