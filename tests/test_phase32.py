"""Texteditor der GUI (Liste, Ändern, Zurücksetzen, Prüfung, Vorschau) und das Neuladen des Themes in der laufenden BBS."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import server as server_mod
from phosphor.gui_admin import Data
from phosphor.gui_menus import MenuStore
from phosphor.gui_texts import MAX_LEN, TextStore, ansi_runs, code_warnings
from phosphor.theme import Theme
from test_folders import until
from test_phase29 import make_instance
from test_phase5a import Base, ENTER
from test_phosphor import Client

HERE = Path(__file__).resolve().parent.parent
DEFAULT_DE = json.loads((HERE / "phosphor/themes/default/lang/de.json").read_text(encoding="utf-8"))
DEFAULT_EN = json.loads((HERE / "phosphor/themes/default/lang/en.json").read_text(encoding="utf-8"))


class Mixin:
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = make_instance(self.tmp.name)
        self.log = []
        self.store = TextStore(self.base, self.log.append)

    def tearDown(self):
        self.tmp.cleanup()

    def err(self, fn, *a, **k):
        with self.assertRaises(ValueError) as cm:
            fn(*a, **k)
        return str(cm.exception)

    def lang_file(self, lang="de"):
        return self.base / "themes" / "default" / "lang" / ("%s.json" % lang)

    def stored(self, lang="de"):
        p = self.lang_file(lang)
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    def item(self, key):
        return next(i for i in self.store.texts()["items"] if i["key"] == key)


# --- Liste ---------------------------------------------------------------------------------------
class ListTests(Mixin, unittest.TestCase):
    def test_lists_every_text_in_both_languages_with_groups_and_placeholders(self):
        d = self.store.texts()
        self.assertEqual(d["languages"], ["de", "en"])
        self.assertEqual(len(d["items"]), len(DEFAULT_EN))
        self.assertEqual(d["changed"], 0)
        it = self.item("action.unknown")
        self.assertEqual(it["group"], "action")
        self.assertEqual(it["values"]["en"], DEFAULT_EN["action.unknown"])
        self.assertEqual(it["fields"], ["name"])
        self.assertEqual(it["changed"], [])
        self.assertEqual(it["missing"], [])
        self.assertFalse(it["custom"])
        self.assertEqual(sum(g["count"] for g in d["groups"]), len(d["items"]))
        self.assertTrue(all(g["label"] for g in d["groups"]))

    def test_offers_the_codes_the_bbs_really_knows(self):
        d = self.store.texts()
        self.assertIn("UN", [m["code"] for m in d["mci"]])
        self.assertIn("BN", [m["code"] for m in d["mci"]])
        self.assertIn("CL", [m["code"] for m in d["control"]])

    def test_own_menu_texts_are_listed_as_custom_and_cannot_be_reset(self):
        MenuStore(self.base, self.log.append).menu_save(
            id="spiele", is_new=True, title={"de": "Spiele", "en": "Games"},
            items=[{"key": "Q", "text": {"de": "Zurück", "en": "Back"}, "actions": "back"}])
        keys = [i["key"] for i in self.store.texts()["items"] if i["custom"]]
        self.assertTrue(keys)
        self.assertIn("eigenen Menü", self.err(self.store.text_reset, keys[0]))


# --- Speichern -----------------------------------------------------------------------------------
class SaveTests(Mixin, unittest.TestCase):
    def test_only_the_changed_language_is_written_as_an_override(self):
        r = self.store.text_save("action.unknown", {"de": "|14Ach nein: {name}"})
        self.assertTrue(r["ok"])
        self.assertEqual(self.stored("de"), {"action.unknown": "|14Ach nein: {name}"})
        self.assertFalse(self.lang_file("en").exists())
        it = self.item("action.unknown")
        self.assertEqual(it["values"]["de"], "|14Ach nein: {name}")
        self.assertEqual(it["changed"], ["de"])
        self.assertEqual(it["defaults"], {"de": DEFAULT_DE["action.unknown"]})
        self.assertEqual(self.store.texts()["changed"], 1)
        self.assertTrue(any("saved text action.unknown" in l for l in self.log))

    def test_the_built_in_theme_is_never_touched(self):
        before = (HERE / "phosphor/themes/default/lang/de.json").read_bytes()
        self.store.text_save("action.unknown", {"de": "x {name}", "en": "y {name}"})
        self.assertEqual((HERE / "phosphor/themes/default/lang/de.json").read_bytes(), before)

    def test_saving_the_built_in_text_again_removes_the_override(self):
        self.store.text_save("action.unknown", {"de": "x {name}"})
        self.store.text_save("action.unknown", {"de": DEFAULT_DE["action.unknown"]})
        self.assertEqual(self.stored("de"), {})
        self.assertEqual(self.item("action.unknown")["changed"], [])

    def test_other_overrides_stay_and_the_previous_file_is_kept_as_bak(self):
        self.store.text_save("action.unknown", {"de": "eins {name}"})
        self.store.text_save("login.deleted", {"de": "weg"})
        self.assertEqual(self.stored("de"), {"action.unknown": "eins {name}", "login.deleted": "weg"})
        bak = self.lang_file("de").with_suffix(".json.bak")
        self.assertEqual(json.loads(bak.read_text(encoding="utf-8")), {"action.unknown": "eins {name}"})

    def test_line_breaks_and_colours_are_kept_and_windows_line_ends_are_normalised(self):
        self.store.text_save("login.deleted", {"en": "|12Line one\r\n|10Line two"})
        self.assertEqual(self.stored("en")["login.deleted"], "|12Line one\n|10Line two")

    def test_unknown_keys_languages_and_empty_requests_are_refused(self):
        self.assertIn("gibt es nicht", self.err(self.store.text_save, "gibt.es.nicht", {"de": "x"}))
        self.assertIn("gibt es nicht", self.err(self.store.text_save, "../x", {"de": "x"}))
        self.assertIn("Sprache", self.err(self.store.text_save, "action.unknown", {"fr": "x"}))
        self.assertIn("kein Text", self.err(self.store.text_save, "action.unknown", {}))
        self.assertIn("kein Text", self.err(self.store.text_save, "action.unknown", None))
        self.assertIn("fehlt", self.err(self.store.text_save, "action.unknown", {"de": 5}))
        self.assertFalse(self.lang_file("de").exists())

    def test_control_characters_empty_and_huge_texts_are_refused(self):
        self.assertIn("Steuerzeichen", self.err(self.store.text_save, "login.deleted", {"de": "a\x1b[31mb"}))
        self.assertIn("Steuerzeichen", self.err(self.store.text_save, "login.deleted", {"de": "a\x00b"}))
        self.assertIn("leer", self.err(self.store.text_save, "login.deleted", {"de": ""}))
        self.assertIn("zu lang", self.err(self.store.text_save, "login.deleted", {"de": "x" * (MAX_LEN + 1)}))
        self.store.text_save("login.deleted", {"de": "x" * MAX_LEN})               # genau an der Grenze geht
        self.assertFalse(any("\x1b" in v for v in self.stored("de").values()))

    def test_only_the_placeholders_of_the_text_are_allowed(self):
        msg = self.err(self.store.text_save, "action.unknown", {"de": "{foo}"})
        self.assertIn("{foo}", msg)
        self.assertIn("{name}", msg)                                              # nennt, was erlaubt ist
        self.assertIn("keine Platzhalter", self.err(self.store.text_save, "login.deleted", {"de": "{name}"}))
        for bad in ("{name.__class__}", "{name[0]}", "{0}", "{name!r}", "{name:>9}"):
            self.assertTrue(self.err(self.store.text_save, "action.unknown", {"de": bad}), bad)
        self.store.text_save("action.unknown", {"de": "{name} und {name}"})        # mehrfach ist in Ordnung
        self.assertFalse(self.lang_file("en").exists())

    def test_unbalanced_braces_are_explained_and_doubled_braces_are_fine(self):
        self.assertIn("geschweiften Klammern", self.err(self.store.text_save, "login.deleted", {"de": "a { b"}))
        self.assertIn("geschweiften Klammern", self.err(self.store.text_save, "login.deleted", {"de": "a } b"}))
        self.store.text_save("login.deleted", {"de": "Klammern {{so}}"})
        self.assertEqual(self.stored("de")["login.deleted"], "Klammern {{so}}")

    def test_all_languages_are_checked_before_anything_is_written(self):
        self.err(self.store.text_save, "action.unknown", {"de": "gut {name}", "en": "schlecht {foo}"})
        self.assertFalse(self.lang_file("de").exists())

    def test_unknown_colour_codes_are_warned_about_but_saved(self):
        r = self.store.text_save("login.deleted", {"de": "|99Hallo |ZZ"})
        self.assertEqual(len(r["warnings"]), 2)
        self.assertEqual(self.stored("de")["login.deleted"], "|99Hallo |ZZ")

    def test_a_broken_override_file_is_reported_and_left_alone(self):
        self.lang_file("de").parent.mkdir(parents=True)
        self.lang_file("de").write_text("{ kaputt", encoding="utf-8")
        self.assertTrue(self.err(self.store.text_save, "login.deleted", {"de": "x"}))
        self.assertEqual(self.lang_file("de").read_text(encoding="utf-8"), "{ kaputt")


# --- Zurücksetzen --------------------------------------------------------------------------------
class ResetTests(Mixin, unittest.TestCase):
    def test_reset_restores_the_built_in_text_in_all_changed_languages(self):
        self.store.text_save("action.unknown", {"de": "a {name}", "en": "b {name}"})
        self.store.text_save("login.deleted", {"de": "bleibt"})
        r = self.store.text_reset("action.unknown")
        self.assertIn("zurückgesetzt", r["message"])
        self.assertEqual(self.stored("de"), {"login.deleted": "bleibt"})
        self.assertEqual(self.stored("en"), {})
        self.assertEqual(self.item("action.unknown")["values"]["de"], DEFAULT_DE["action.unknown"])
        self.assertTrue(any("reset text action.unknown" in l for l in self.log))

    def test_reset_can_be_limited_to_one_language(self):
        self.store.text_save("action.unknown", {"de": "a {name}", "en": "b {name}"})
        self.store.text_reset("action.unknown", ["en"])
        self.assertEqual(self.stored("de"), {"action.unknown": "a {name}"})
        self.assertEqual(self.stored("en"), {})

    def test_resetting_an_unchanged_text_does_nothing_and_says_so(self):
        n = len(self.log)
        self.assertIn("nicht geändert", self.store.text_reset("action.unknown")["message"])
        self.assertEqual(len(self.log), n)
        self.assertIn("gibt es nicht", self.err(self.store.text_reset, "gibt.es.nicht"))
        self.assertIn("Ungültige Sprache", self.err(self.store.text_reset, "action.unknown", ["fr"]))


# --- Vorschau ------------------------------------------------------------------------------------
class PreviewTests(Mixin, unittest.TestCase):
    def test_colours_and_the_mci_codes_are_rendered_like_in_the_terminal(self):
        r = self.store.text_preview("|12Hallo |UN, willkommen bei |BN!")
        self.assertEqual(r["lines"], [[["Hallo Alice, willkommen bei T!", 9, 0]]])      # |12 = helles Rot
        self.assertEqual(r["problem"], "")
        self.assertEqual(r["warnings"], [])

    def test_colour_changes_split_the_line_into_runs_with_foreground_and_background(self):
        r = self.store.text_preview("|15A|20B|RSC")
        self.assertEqual(r["lines"], [[["A", 15, 0], ["B", 15, 1], ["C", 7, 0]]])

    def test_placeholders_get_example_values_and_are_listed(self):
        r = self.store.text_preview("Hallo {name}, {n:d} Treffer")
        self.assertEqual(r["fields"], ["n", "name"])
        self.assertEqual(r["lines"][0][0][0], "Hallo <name>, 1 Treffer")

    def test_long_lines_wrap_at_80_columns_and_line_breaks_start_new_lines(self):
        r = self.store.text_preview("x" * 100)
        self.assertEqual([len(l[0][0]) for l in r["lines"]], [80, 20])
        r = self.store.text_preview("eins\nzwei")
        self.assertEqual([l[0][0] for l in r["lines"]], ["eins", "zwei"])

    def test_broken_braces_are_a_message_not_a_crash(self):
        r = self.store.text_preview("kaputt {")
        self.assertIn("geschweiften Klammern", r["problem"])
        self.assertEqual(r["lines"][0][0][0], "kaputt {")

    def test_unknown_codes_are_warned_about_once(self):
        r = self.store.text_preview("|99 |99 |QQ")
        self.assertEqual(len(r["warnings"]), 2)
        self.assertEqual(code_warnings("|01|UN|PI|CL"), [])

    def test_control_characters_and_huge_texts_are_refused(self):
        self.assertIn("Steuerzeichen", self.err(self.store.text_preview, "a\x1bb"))
        self.assertIn("zu lang", self.err(self.store.text_preview, "x" * (MAX_LEN + 1)))
        self.assertTrue(self.err(self.store.text_preview, None))

    def test_ansi_runs_reads_plain_ansi_too(self):
        self.assertEqual(ansi_runs("\x1b[1;31mrot\x1b[0m weiß\x1b[2J"), [[["rot", 9, 0], [" weiß", 7, 0]]])
        self.assertEqual(ansi_runs("\x1b[44mblau\x1b[0m"), [[["blau", 7, 4]]])


# --- Anbindung an die Oberfläche -----------------------------------------------------------------
class DataTests(Mixin, unittest.TestCase):
    def test_the_gui_data_layer_offers_the_text_functions(self):
        d = Data(self.base)
        self.assertEqual(len(d.read("texts", {})["items"]), len(DEFAULT_EN))
        self.assertTrue(d.write("text_save", {"key": "login.deleted", "values": {"de": "weg"}})["ok"])
        self.assertEqual(d.read("texts", {})["changed"], 1)
        self.assertEqual(d.write("text_preview", {"text": "|10x", "lang": "de"})["lines"], [[["x", 10, 0]]])
        self.assertTrue(d.write("text_reset", {"key": "login.deleted"})["ok"])

    def test_changes_through_the_gui_are_audited(self):
        d = Data(self.base)
        d.write("text_save", {"key": "login.deleted", "values": {"de": "weg"}})
        audit = (self.base / "data" / "logs" / "audit.log").read_text(encoding="utf-8")
        self.assertIn("[GUI] saved text login.deleted (de)", audit)

    def test_unknown_calls_stay_refused(self):
        d = Data(self.base)
        self.assertIn("Unbekannte", self.err(d.read, "text_save", {}))
        self.assertIn("Unbekannte", self.err(d.write, "texts", {}))

    def test_the_page_has_the_tab_and_the_editor(self):
        page = (HERE / "phosphor/gui_static/index.html").read_text(encoding="utf-8")
        self.assertIn('["texts","Texte"]', page)
        self.assertIn("function viewTexts", page)
        self.assertIn("function openText", page)
        self.assertIn('"text_preview"', page)


# --- Neu laden des Themes -------------------------------------------------------------------------
class ThemeReloadTests(Mixin, unittest.TestCase):
    def test_signature_changes_when_a_theme_file_changes(self):
        theme = Theme(self.base, "default")
        before = theme.signature()
        self.assertEqual(theme.signature(), before)
        self.store.text_save("login.deleted", {"en": "gone"})
        self.assertNotEqual(theme.signature(), before)

    def test_reload_reads_the_new_texts_and_keeps_what_plugins_added(self):
        theme = Theme(self.base, "default")
        theme.add_lang("en", {"plug.hello": "Hello from a plugin"})
        theme.add_menu_item("main", {"key": "Z", "text": "plug.hello", "action": "back", "level": 0})
        self.store.text_save("login.deleted", {"en": "gone for good"})
        fresh = theme.reload()
        self.assertEqual(fresh.t("en", "login.deleted"), "gone for good")
        self.assertEqual(fresh.t("en", "plug.hello"), "Hello from a plugin")
        self.assertIn("Z", [i["key"] for i in fresh.menus()["main"]["items"]])
        self.assertEqual(theme.t("en", "login.deleted"), DEFAULT_EN["login.deleted"])      # das alte Theme bleibt unverändert
        self.assertIn("Z", [i["key"] for i in fresh.reload().menus()["main"]["items"]])     # und überlebt mehrere Neuladungen

    def test_a_broken_file_makes_reload_fail(self):
        theme = Theme(self.base, "default")
        p = self.lang_file("en")
        p.parent.mkdir(parents=True)
        p.write_text("{ kaputt", encoding="utf-8")
        with self.assertRaises(ValueError):
            theme.reload()


class LiveReloadTests(Base):
    def prepare(self):
        self._old = server_mod.ACCOUNT_CHECK_SECONDS
        server_mod.ACCOUNT_CHECK_SECONDS = 0.05              # der Wächter schaut hier alle 50 ms statt alle 2 s
        (self.base / "themes" / "default" / "lang").mkdir(parents=True)

    async def asyncTearDown(self):
        server_mod.ACCOUNT_CHECK_SECONDS = self._old
        await super().asyncTearDown()

    def write(self, text, lang="en", key="who.header"):
        p = self.base / "themes" / "default" / "lang" / ("%s.json" % lang)
        p.write_text(json.dumps({key: text}), encoding="utf-8")

    async def stop_watcher(self):
        """Den Wächter anhalten, damit der Test `check_theme` selbst und ohne Wettlauf aufruft."""
        self.server._watch_task.cancel()
        await asyncio.sleep(0.1)

    async def waited(self, fn, timeout=5):
        end = asyncio.get_running_loop().time() + timeout
        while not fn():
            if asyncio.get_running_loop().time() > end:
                self.fail("nicht eingetreten")
            await asyncio.sleep(0.05)

    async def test_nothing_changes_while_the_files_stay_the_same(self):
        old = self.server.theme
        await asyncio.sleep(0.3)
        self.assertIs(self.server.theme, old)
        self.assertFalse(self.server.check_theme())

    async def test_the_running_server_notices_a_changed_text_by_itself(self):
        self.assertEqual(self.server.theme.t("en", "who.header"), DEFAULT_EN["who.header"])
        with self.assertLogs("phosphor.audit", level="INFO") as cm:
            self.write("ZEBRA-KOPF")
            await self.waited(lambda: self.server.theme.t("en", "who.header") == "ZEBRA-KOPF")
        self.assertTrue(any("theme reloaded" in l for l in cm.output))

    async def test_a_logged_in_caller_sees_the_new_text_without_calling_again(self):
        c = await self.telnet_login("alice")
        self.write("ZEBRA-KOPF")
        await self.waited(lambda: self.server.theme.t("en", "who.header") == "ZEBRA-KOPF")
        c.send("W")
        await until(c, "ZEBRA-KOPF")

    async def test_a_broken_file_keeps_the_old_theme_until_it_is_repaired(self):
        await self.stop_watcher()
        p = self.base / "themes" / "default" / "lang" / "en.json"
        p.write_text("{ kaputt", encoding="utf-8")
        with self.assertLogs("phosphor.audit", level="INFO") as cm:
            self.assertFalse(self.server.check_theme())
        self.assertEqual(self.server.theme.t("en", "who.header"), DEFAULT_EN["who.header"])
        self.assertTrue(any("theme reload failed" in l for l in cm.output))
        self.write("repariert")
        self.assertTrue(self.server.check_theme())
        self.assertEqual(self.server.theme.t("en", "who.header"), "repariert")

    async def test_plugin_additions_survive_a_reload(self):
        await self.stop_watcher()
        self.server.theme.add_lang("en", {"plug.hello": "Hi"})
        self.write("neu")
        self.assertTrue(self.server.check_theme())
        self.assertEqual(self.server.theme.t("en", "plug.hello"), "Hi")


if __name__ == "__main__":
    unittest.main()
