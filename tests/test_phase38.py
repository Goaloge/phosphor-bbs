"""ANSI-Editor: Bilder lesen und schreiben (Pipe-Codes, ANSI, SAUCE) und die Befehle der Oberfläche."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from phosphor import ansiart, terminal
from phosphor.gui_admin import Data
from phosphor.theme import PKG_THEMES, read_art
from test_phase29 import make_instance


def cells(art):
    """Vergleichbare Form: bei Leerzeichen zählt die Vordergrundfarbe nicht, leere Enden fallen weg."""
    out = []
    for r in art["rows"]:
        line = [(c, f if c != " " else None, b) for c, f, b in zip(r["c"], r["f"], r["b"])]
        while line and line[-1][0] == " " and line[-1][2] == "0":
            line.pop()
        out.append(line)
    while out and not out[-1]:
        out.pop()
    return out


def row(c, f="7", b="0"):
    return {"c": c, "f": f * len(c), "b": b * len(c)}


class ParseTests(unittest.TestCase):
    def test_pipe_codes(self):
        a = ansiart.parse("|CL|12A|20B|16C\nD|CRE |UN|PI12")
        self.assertTrue(a["clear"])
        self.assertEqual([r["c"] for r in a["rows"]], ["ABC", "D", "E |UN|12"])
        self.assertEqual((a["rows"][0]["f"], a["rows"][0]["b"]), ("ccc", "040"))

    def test_ansi_sequences(self):
        a = ansiart.parse("\x1b[1;31;44mX\x1b[0m\x1b[3CY\x1b[2;1HZ\x1b[s\x1b[5;5H.\x1b[u!")
        self.assertEqual(a["rows"][0]["c"], "X   Y")
        self.assertEqual((a["rows"][0]["f"][0], a["rows"][0]["b"][0]), ("c", "1"))          # hellrot auf blau
        self.assertEqual(a["rows"][1]["c"], "Z!")
        self.assertEqual(a["rows"][4]["c"], "    .")

    def test_wrap_only_when_something_follows(self):
        self.assertEqual([len(r["c"]) for r in ansiart.parse("x" * 40 + "\ny", 40)["rows"]], [40, 1])
        self.assertEqual([len(r["c"]) for r in ansiart.parse("x" * 45, 40)["rows"]], [40, 5])

    def test_limits(self):
        self.assertTrue(ansiart.parse("a\n" * 500)["cut"])
        self.assertEqual(len(ansiart.parse("a\n" * 500)["rows"]), ansiart.MAX_ROWS)
        self.assertEqual(ansiart.parse("a", 10_000)["width"], ansiart.MAX_WIDTH)
        ansiart.parse("\x1b[999999999;999999999HX\x1b[999999999C\x1b[999999999BY")


class WriteTests(unittest.TestCase):
    def test_every_theme_picture_survives_both_formats(self):
        files = list(PKG_THEMES.rglob("*.ans"))
        self.assertGreater(len(files), 10)
        for p in files:
            a = ansiart.parse(read_art(p.read_bytes()))
            pipe = ansiart.parse(ansiart.to_pipe(a["rows"], 80, a["clear"]))
            ans = ansiart.parse(read_art(ansiart.to_ans(a["rows"], 80, a["clear"])))
            self.assertEqual(cells(pipe), cells(a), p.name)
            self.assertEqual(cells(ans), cells(a), p.name)

    def test_literal_bars_are_not_read_as_colours(self):
        rows = [row("a|12 b|CL c|UN")]
        text = ansiart.to_pipe(rows)
        self.assertIn("|PI12", text)
        self.assertIn("|UN", text)                                          # Platzhalter bleibt ein Platzhalter
        self.assertEqual(ansiart.parse(text)["rows"][0]["c"], "a|12 b|CL c|UN")
        self.assertIn("a|12 b|CL c", terminal.render(text, {}, ansi=False))

    def test_background_does_not_run_past_the_line(self):
        text = ansiart.to_pipe([row("  ", b="4"), row("x")])
        self.assertIn("|20  |16\n", text)

    def test_ans_has_sauce_and_cp437(self):
        raw = ansiart.to_ans([row("█▀x€")], 80, True, "Titel")
        body, _, sauce = raw.partition(b"\x1a")
        self.assertIn(b"\xdb\xdfx?", body)
        self.assertEqual((len(sauce), sauce[:7], sauce[7:12]), (128, b"SAUCE00", b"Titel"))

    def test_bad_data_is_refused(self):
        for bad in ("x", [{"c": "a"}], [{"c": "ab", "f": "7", "b": "00"}], [row("\x1b")], [row("a", "g")], [row("a", "7", "9")],
                    [row("x" * 81)], [row("a")] * 201):
            with self.assertRaises(ValueError, msg=repr(bad)[:60]):
                ansiart.to_pipe(bad)


class GuiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = make_instance(self.tmp.name)
        self.data = Data(self.base)

    def tearDown(self):
        self.tmp.cleanup()

    def test_load_save_export(self):
        name = "willkommen.de.ans"
        with self.assertRaises(ValueError):
            self.data.read("art_load", {"name": name})
        self.data.write("art_save", {"name": name, "rows": [row("Hallo", "c")], "width": 80, "clear": True})
        art = self.data.read("art_load", {"name": name})
        self.assertEqual((art["source"], art["clear"], art["rows"][0]["c"], art["rows"][0]["f"]), ("own", True, "Hallo", "ccccc"))
        out = self.data.write("art_export", {"rows": art["rows"], "width": 80})
        self.assertEqual(Path(out["path"]).parent.name, "export")
        self.assertIn(b"Hallo", Path(out["path"]).read_bytes())
        with self.assertRaises(ValueError):
            self.data.write("art_export", {"rows": art["rows"], "title": "../x"})

    def test_builtin_pictures_open_and_wide_names_set_the_width(self):
        builtin = self.data.read("screens", {})["builtin"]
        self.assertEqual(self.data.read("art_load", {"name": builtin[0]})["source"], "builtin")
        self.data.write("art_save", {"name": "x.w132.ans", "rows": [row("y" * 132)], "width": 132})
        art = self.data.read("art_load", {"name": "x.w132.ans"})
        self.assertEqual((art["width"], len(art["rows"][0]["c"])), (132, 132))

    def test_names_cannot_leave_the_folder(self):
        for name in ("../x.ans", "a/b.ans", "x.txt", "/etc/passwd"):
            for op, args in (("art_load", {}), ("art_save", {"rows": [row("a")]})):
                with self.assertRaises(ValueError, msg=name):
                    (self.data.read if op == "art_load" else self.data.write)(op, dict(args, name=name))

    def test_bad_width(self):
        for width in (True, "80", 5, 1000):
            with self.assertRaises(ValueError):
                self.data.write("art_save", {"name": "a.ans", "rows": [row("a")], "width": width})

    def test_page_has_the_editor(self):
        page = (ROOT / "phosphor" / "gui_static" / "index.html").read_text(encoding="utf-8")
        for needle in ('["ansi","ANSI-Editor"]', "function viewAnsi()", "ansi: viewAnsi", '"art_save"', "art_load?name="):
            self.assertIn(needle, page)


if __name__ == "__main__":
    unittest.main()
