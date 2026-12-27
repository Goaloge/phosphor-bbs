"""Persönliche Einstellungen: Menü-Bedienung, Bildschirmgröße, Standard-Protokoll (und die Terminalbreite für Anzeigedateien)."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import re
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import test_gui_admin
from phosphor import actions, files, profile
from phosphor.db import Database, MIGRATIONS
from phosphor.gui_admin import Data
from phosphor.terminal import Terminal
from phosphor.theme import Theme
from test_folders import until
from test_phase5a import Base, ENTER
from test_phosphor import Client

async def raw_until(c, text, timeout=12):
    """Wie `until`, aber mit den ANSI-Folgen (um den Lightbar-Balken zu erkennen)."""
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
    return head


BAR = "\x1b[44m"                                     # Hintergrundfarbe des Lightbar-Balkens (|17)


class TerminalSizeTests(unittest.TestCase):
    def term(self, w, h):
        return Terminal(SimpleNamespace(width=w, height=h), 900)

    def test_columns_are_not_capped_but_layout_width_is(self):
        t = self.term(132, 40)
        self.assertEqual((t.columns, t.width, t.height), (132, 80, 40))
        t = self.term(60, 24)
        self.assertEqual((t.columns, t.width, t.height), (60, 60, 24))

    def test_user_override_wins_per_value(self):
        t = self.term(80, 24)
        t.size_override = (150, 50)
        self.assertEqual((t.columns, t.width, t.height), (150, 80, 50))
        t.size_override = (0, 50)                                   # nur die Höhe überschrieben
        self.assertEqual((t.columns, t.height), (80, 50))
        t.size_override = (100, 0)
        self.assertEqual((t.columns, t.height), (100, 24))
        t.size_override = (0, 0)
        self.assertEqual((t.columns, t.height), (80, 24))

    def test_valid_size(self):
        for w, h in ((0, 0), (40, 10), (200, 100), (80, 0), (0, 25), (132, 43)):
            self.assertTrue(profile.valid_size(w, h), (w, h))
        for w, h in ((39, 0), (201, 0), (0, 9), (0, 101), (-1, 0), (80, -5), (500, 500)):
            self.assertFalse(profile.valid_size(w, h), (w, h))


class MigrationTests(unittest.TestCase):
    def test_migration_15_upgrades_an_existing_database(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "old.db"
            con = sqlite3.connect(str(path), isolation_level=None)
            for sql in MIGRATIONS[:14]:
                con.executescript(sql)
            con.execute("PRAGMA user_version=14")
            con.close()
            db = Database(path)
            try:
                self.assertEqual(db.conn.execute("PRAGMA user_version").fetchone()[0], len(MIGRATIONS))
                self.assertGreaterEqual(len(MIGRATIONS), 15)
                u = db.get_user(db.create_user("neu", "h", level=10))
                self.assertEqual((u["screen_width"], u["screen_height"], u["protocol"], u["menu_mode"]), (0, 0, "", ""))
                db.update_user(u["id"], screen_width=100, screen_height=30, protocol="Y", menu_mode="line")
                u = db.get_user(u["id"])
                self.assertEqual((u["screen_width"], u["screen_height"], u["protocol"], u["menu_mode"]), (100, 30, "Y", "line"))
            finally:
                db.close()


class FakeSession:
    """Gerade genug Sitzung für choose_protocol und set_protocol."""

    def __init__(self, protocol="", keys=()):
        self.user = {"id": 1, "protocol": protocol}
        self.said, self.keys, self.updates = [], list(keys), []
        self.server = SimpleNamespace(config=SimpleNamespace(sz_path="", rz_path=""),
                                      db=SimpleNamespace(update_user=lambda uid, **kw: self.updates.append(kw)))
        self.term = SimpleNamespace(read_key=self._read_key, send=self._send, ansi=False, height=25)

    async def _read_key(self):
        if not self.keys:
            raise AssertionError("es wurde nach einer Taste gefragt")
        return self.keys.pop(0)

    async def _send(self, text, ctx=None):
        pass

    async def prompt(self, key, width=40, **kw):
        return self.keys.pop(0)

    async def say(self, key, nl=True, **kw):
        self.said.append((key, kw))

    def t(self, key, **kw):
        return key

    async def pause(self):
        pass


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._orig = files._zmodem

    def tearDown(self):
        files._zmodem = self._orig

    def zmodem(self, available):
        files._zmodem = lambda s: ("sz", "rz") if available else (None, None)

    async def test_fixed_protocol_skips_the_question(self):
        self.zmodem(False)
        for key, name in (("Y", "Ymodem-Batch"), ("1", "Xmodem-1K"), ("X", "Xmodem-CRC")):
            s = FakeSession(protocol=key)                           # keine Taste vorbereitet: Nachfrage wäre ein Fehler
            self.assertEqual(await files.choose_protocol(s, "down"), key)
            self.assertEqual(s.said[0], ("xfer.fixed", {"proto": name}))
            self.assertEqual(s.protocol, key)

    async def test_fixed_zmodem_needs_the_program(self):
        self.zmodem(True)
        s = FakeSession(protocol="Z")
        self.assertEqual(await files.choose_protocol(s, "up"), "Z")
        self.zmodem(False)                                          # ohne sz/rz: wie ohne Voreinstellung nachfragen
        s = FakeSession(protocol="Z", keys=["Y"])
        self.assertEqual(await files.choose_protocol(s, "up"), "Y")
        self.assertEqual(s.said[0][0], "xfer.choose")

    async def test_no_preference_or_unknown_value_still_asks(self):
        self.zmodem(False)
        for pref in ("", "Q", None):
            s = FakeSession(protocol=pref, keys=["X"])
            self.assertEqual(await files.choose_protocol(s, "down"), "X")
            self.assertEqual(s.said[0][0], "xfer.choose")
        s = FakeSession(protocol="", keys=["Q"])                     # Abbrechen bleibt möglich
        self.assertIsNone(await files.choose_protocol(s, "down"))

    async def test_choose_from_list_without_zmodem(self):
        self.zmodem(False)
        s = FakeSession(protocol="", keys=["3", "", "9", "1"])          # Liste: fragen, Ymodem, Xmodem-1K, Xmodem-CRC
        await actions.set_protocol(s, "")
        self.assertEqual(s.user["protocol"], "1")
        await actions.set_protocol(s, "")                               # Enter: nichts ändern
        await actions.set_protocol(s, "")                               # Nummer außerhalb: nichts ändern
        self.assertEqual(s.updates, [{"protocol": "1"}])
        await actions.set_protocol(s, "")
        self.assertEqual(s.user["protocol"], "")

    async def test_choose_from_list_with_zmodem_and_stale_value(self):
        self.zmodem(True)
        s = FakeSession(protocol="", keys=["2"])
        await actions.set_protocol(s, "")
        self.assertEqual(s.user["protocol"], "Z")
        self.zmodem(False)
        s = FakeSession(protocol="Z", keys=["1"])                       # Zmodem gespeichert, aber nicht mehr vorhanden
        await actions.set_protocol(s, "")
        self.assertEqual(s.user["protocol"], "")


class PrefsFlowTests(Base):
    async def login(self, handle="alice", term="3"):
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
        return c

    async def profile_menu(self, c):
        await c.expect("Main Menu")
        c.send("P")
        await c.expect("My Profile")

    async def test_menu_style_cycles_and_is_saved(self):
        c = await self.login()
        await self.profile_menu(c)
        for number, expected_text, expected_db in (("2", "hotkeys only", "hotkeys"), ("3", "Key + Enter", "line"),
                                                   ("1", "Lightbar + hotkeys", "")):
            c.send("M" + (ENTER if self.db.get_user(self.alice)["menu_mode"] == "line" else ""))      # im Zeilenmodus braucht es Enter
            await c.expect("Number")
            c.send(number + ENTER)
            await c.expect("Menu style: ")
            await c.expect(expected_text)
            await c.expect("press any key")
            c.send(" ")
            await c.expect("My Profile")
            self.assertEqual(self.db.get_user(self.alice)["menu_mode"], expected_db)
        c.send("Q")
        await c.expect("Main Menu")

    async def test_profile_info_lists_the_settings(self):
        self.db.update_user(self.alice, menu_mode="hotkeys", screen_width=100, screen_height=30, protocol="Y")
        c = await self.login()
        await self.profile_menu(c)
        c.send("I")
        shown = await until(c, "press any key")
        for text in ("Menu style", "hotkeys only (no bar)", "Screen", "100x30", "Protocol", "Ymodem-Batch"):
            self.assertIn(text, shown)

    async def test_lightbar_follows_the_menu_style_in_ansi(self):
        c = await self.login(term="1")                                # UTF-8 mit ANSI-Farben
        await c.expect("Main Menu")
        self.assertIn(BAR, await raw_until(c, "redraw"))                  # Standard: markierte Zeile
        c.send("Q")
        await c.expect("Thanks for calling")
        self.db.update_user(self.alice, menu_mode="hotkeys")
        c = await self.login(term="1")
        await c.expect("Main Menu")
        shown = await raw_until(c, "redraw")
        self.assertNotIn(BAR, shown)                                  # ohne Balken
        self.assertIn("Press the key in [brackets]", shown)
        c.send(ENTER)                                                 # Enter löst nichts aus (kein Balken, der etwas markiert)
        c.send("Q")
        await c.expect("Thanks for calling")

    async def test_arrow_keys_do_nothing_without_the_bar(self):
        self.db.update_user(self.alice, menu_mode="hotkeys")
        c = await self.login(term="1")
        await c.expect("Main Menu")
        await c.expect("redraw")
        c.send("\x1b[B")                                              # Pfeil nach unten
        c.send("\x1b[B")
        await asyncio.sleep(0.3)
        self.assertNotIn(BAR, c.buf)                                  # kein Balken, der wandert
        c.send("Q")
        await c.expect("Thanks for calling")

    async def test_line_mode_needs_enter(self):
        self.db.update_user(self.alice, menu_mode="line")
        c = await self.login()
        await c.expect("Main Menu")
        await c.expect("Type the key in [brackets] and press Enter")
        await c.expect("Command: ")
        c.send("O")                                                   # nur die Taste: noch nichts
        with self.assertRaises((AssertionError, asyncio.TimeoutError)):
            await c.expect("One-liner", timeout=0.6)
        c.send(ENTER)
        await c.expect("One-liner")
        await c.expect("Add yours")
        c.send("n")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("Command: ")
        c.send("Z" + ENTER)                                           # unbekannter Befehl: nur wieder fragen
        c.send("?" + ENTER)                                           # neu zeichnen
        await c.expect("Main Menu")
        await c.expect("Command: ")
        c.send("q" + ENTER)                                           # Groß-/Kleinschreibung egal
        await c.expect("Thanks for calling")

    async def test_line_mode_empty_enter_is_ignored(self):
        self.db.update_user(self.alice, menu_mode="line")
        c = await self.login()
        await c.expect("Command: ")
        for _ in range(3):
            c.send(ENTER)
        c.send("Q" + ENTER)
        await c.expect("Thanks for calling")

    async def test_screen_size_prompts_validation_and_reset(self):
        c = await self.login()
        await self.profile_menu(c)
        c.send("G")
        await c.expect("Currently: ")
        await c.expect("automatic (80x24)")
        await c.expect("Width in columns")
        c.send("120" + ENTER)
        await c.expect("Height in rows")
        c.send("40" + ENTER)
        await c.expect("Screen: ")
        await c.expect("120x40")
        await c.expect("press any key")
        c.send(" ")
        u = self.db.get_user(self.alice)
        self.assertEqual((u["screen_width"], u["screen_height"]), (120, 40))
        await c.expect("My Profile")
        for width, height in (("abc", None), ("300", "30"), ("80", "5")):          # ungültig: nichts ändern
            c.send("G")
            await c.expect("Width in columns (40-200) [120]")
            c.send(width + ENTER)
            if height is not None:
                await c.expect("Height in rows (10-100) [40]")
                c.send(height + ENTER)
            await c.expect("Invalid size")
            await c.expect("press any key")
            c.send(" ")
            await c.expect("My Profile")
            u = self.db.get_user(self.alice)
            self.assertEqual((u["screen_width"], u["screen_height"]), (120, 40), (width, height))
        c.send("G")                                                                  # Enter behält beide Werte
        await c.expect("Width in columns")
        c.send(ENTER)
        await c.expect("Height in rows")
        c.send(ENTER)
        await c.expect("120x40")
        await c.expect("press any key")
        c.send(" ")
        await c.expect("My Profile")
        c.send("G")                                                                  # 0 = wieder automatisch
        await c.expect("Width in columns")
        c.send("0" + ENTER)
        await c.expect("Height in rows")
        c.send("0" + ENTER)
        await c.expect("automatic (80x24)")
        u = self.db.get_user(self.alice)
        self.assertEqual((u["screen_width"], u["screen_height"]), (0, 0))

    async def test_screen_size_decides_which_width_variant_is_shown(self):
        d = self.base / "themes" / "default" / "screens"
        d.mkdir(parents=True, exist_ok=True)
        (d / "login1.ans").write_text("SCHMAL-80", encoding="utf-8")
        (d / "login1.w100.ans").write_text("BREIT-100", encoding="utf-8")
        self.server.theme = Theme(self.base, "default")
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        c = Client(r, w)                                                               # normales Terminal: 80 Spalten
        await c.expect("Language")
        c.send("E")
        await c.expect("Choose")
        c.send("3")
        await c.expect("Handle")
        c.send("alice" + ENTER)
        await c.expect("Password")
        c.send("password1" + ENTER)
        await c.expect("SCHMAL-80")
        self.db.update_user(self.alice, screen_width=100)                              # eigene Breite 100 -> die breite Variante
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
        await c.expect("BREIT-100")

    async def test_protocol_setting_cycles_in_the_profile(self):
        c = await self.login()
        await self.profile_menu(c)
        c.send("R")
        await c.expect("Number")
        c.send("2" + ENTER)
        await c.expect("Default protocol: ")
        await c.expect("press any key")
        c.send(" ")
        self.assertIn(self.db.get_user(self.alice)["protocol"], ("Z", "Y"))             # Zmodem nur, wenn sz/rz da sind

    async def test_menu_texts_exist_in_both_languages(self):
        for lang in ("de", "en"):
            tr = self.server.theme
            for key in ("menu.profile.menumode", "menu.profile.screen", "menu.profile.protocol", "menu.prompt", "menu.hint.line",
                        "xfer.fixed", "prefs.menumode.default", "prefs.menumode.hotkeys", "prefs.menumode.line", "prefs.screen.bad",
                        "prefs.protocol.ask", "prefs.screen.auto", "prefs.screen.now", "prefs.screen.ask.w", "prefs.screen.ask.h"):
                self.assertNotEqual(tr.t(lang, key), key, (lang, key))


class GuiUserTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = test_gui_admin.make_instance(self.tmp.name)
        self.d = Data(self.base)
        self.alice = next(u["id"] for u in self.d.users()["users"] if u["handle"] == "alice")

    def tearDown(self):
        self.tmp.cleanup()

    def err(self, **f):
        with self.assertRaises(ValueError) as cm:
            self.d.user_update(self.alice, **f)
        return str(cm.exception)

    def test_set_and_read_back(self):
        self.d.user_update(self.alice, screen_width="132", screen_height=43, protocol="Y", menu_mode="line")
        u = self.d.user(self.alice)
        self.assertEqual((u["screen_width"], u["screen_height"], u["protocol"], u["menu_mode"]), (132, 43, "Y", "line"))
        self.d.user_update(self.alice, screen_width="", screen_height=None, protocol="", menu_mode="")     # leer = zurück auf automatisch
        u = self.d.user(self.alice)
        self.assertEqual((u["screen_width"], u["screen_height"], u["protocol"], u["menu_mode"]), (0, 0, "", ""))

    def test_validation(self):
        self.assertIn("Bildschirmgröße", self.err(screen_width=20))
        self.assertIn("Bildschirmgröße", self.err(screen_height=5))
        self.assertIn("zwischen 0 und 200", self.err(screen_width=300))
        self.assertIn("ganze Zahl", self.err(screen_width="abc"))
        self.assertIn("Protokoll", self.err(protocol="Q"))
        self.assertIn("Protokoll", self.err(protocol=None))
        self.assertIn("Menü-Bedienung", self.err(menu_mode="lightbar"))
        self.assertIn("Unbekannte Felder", self.err(bogus=1))
        u = self.d.user(self.alice)
        self.assertEqual((u["screen_width"], u["protocol"], u["menu_mode"]), (0, "", ""))         # nichts halb gespeichert

    def test_one_size_value_is_checked_against_the_other(self):
        self.d.user_update(self.alice, screen_height=30)
        self.d.user_update(self.alice, screen_width=100)                                          # Höhe 30 bleibt gültig
        self.assertEqual((self.d.user(self.alice)["screen_width"], self.d.user(self.alice)["screen_height"]), (100, 30))

    def test_audit_and_page(self):
        self.d.write("user_update", {"id": self.alice, "protocol": "1", "menu_mode": "hotkeys"})
        log = (self.base / "data" / "logs" / "audit.log").read_text(encoding="utf-8")
        self.assertIn("[GUI] set protocol of alice to 1", log)
        self.assertIn("[GUI] set menu_mode of alice to hotkeys", log)
        html = (Path(__file__).resolve().parent.parent / "phosphor" / "gui_static" / "index.html").read_text(encoding="utf-8")
        for needle in ("Persönliche Einstellungen", "Menü-Bedienung", "Standard-Protokoll", "screen_width: sw.value", "menu_mode: mmode.value"):
            self.assertIn(needle, html)


if __name__ == "__main__":
    unittest.main()
