"""Hinweis auf neue Versionen (updatecheck)."""
import unittest

from phosphor import updatecheck as uc


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class VersionTests(unittest.TestCase):
    def test_compare(self):
        self.assertTrue(uc.is_newer("v0.36.1", "0.36.0"))
        self.assertTrue(uc.is_newer("0.100.0", "0.99.9"))            # Zahlen, nicht Text
        self.assertFalse(uc.is_newer("0.36.0", "0.36.0"))
        self.assertFalse(uc.is_newer("0.35.9", "0.36.0"))
        self.assertFalse(uc.is_newer("latest", "0.36.0"))
        self.assertFalse(uc.is_newer("0.36", "0.36.0"))


class CheckerTests(unittest.TestCase):
    def make(self, fetcher, enabled=True):
        clock = Clock()
        return uc.Checker("0.36.0", lambda: enabled, fetcher, clock), clock

    def test_shows_newer_version(self):
        c, _ = self.make(lambda: {"tag": "v0.37.0", "url": "https://github.com/x"})
        r = c.poll(wait=True)
        self.assertEqual((r["newer"], r["latest"]), (True, "0.37.0"))

    def test_same_version_is_not_newer(self):
        c, _ = self.make(lambda: {"tag": "v0.36.0", "url": "u"})
        self.assertFalse(c.poll(wait=True)["newer"])

    def test_disabled_makes_no_request(self):
        calls = []
        c, _ = self.make(lambda: calls.append(1), enabled=False)
        self.assertEqual(c.poll(wait=True), {"enabled": False, "newer": False})
        self.assertEqual(calls, [])

    def test_errors_stay_silent_and_retry_later(self):
        calls = []

        def boom():
            calls.append(1)
            raise OSError("kein Netz")
        c, clock = self.make(boom)
        self.assertFalse(c.poll(wait=True)["newer"])
        c.poll(wait=True)
        self.assertEqual(len(calls), 1)                  # nicht bei jedem Aufruf neu
        clock.now += uc.RETRY + 1
        c.poll(wait=True)
        self.assertEqual(len(calls), 2)

    def test_cached_for_twelve_hours(self):
        calls = []

        def ok():
            calls.append(1)
            return {"tag": "v0.37.0", "url": "u"}
        c, clock = self.make(ok)
        c.poll(wait=True)
        clock.now += 3600
        c.poll(wait=True)
        self.assertEqual(len(calls), 1)
        clock.now += uc.MAX_AGE
        c.poll(wait=True)
        self.assertEqual(len(calls), 2)

    def test_fetch_only_accepts_project_links(self):
        import io
        import json
        from unittest import mock
        body = json.dumps({"tag_name": "v1.2.3", "html_url": "https://evil.example/x"}).encode()
        with mock.patch.dict(uc.os.environ, {"PHOSPHOR_NO_UPDATE_CHECK": ""}), \
                mock.patch.object(uc.urllib.request, "urlopen", return_value=io.BytesIO(body)) as op:
            op.return_value.__enter__ = lambda s: s
            op.return_value.__exit__ = lambda *a: None
            r = uc.fetch()
        self.assertEqual(r["url"], uc.PAGE)
        self.assertEqual(op.call_args[0][0].full_url, uc.API)


class PanelPageTests(unittest.TestCase):
    def test_storage_access_is_guarded(self):
        """App-Fenster ohne erlaubten Speicher: ein ungesicherter localStorage-Zugriff bricht das ganze Skript ab (leere Seite)."""
        import re
        from pathlib import Path
        html = (Path(__file__).resolve().parent.parent / "phosphor" / "gui_static" / "index.html").read_text(encoding="utf-8")
        for n, line in enumerate(html.split("\n"), 1):
            if "localStorage" in line:
                self.assertTrue(re.search(r"\btry\b", line), "Zeile %d: localStorage ohne try/catch" % n)

    def test_empty_blocks_are_not_rendered_as_text(self):
        """replaceChildren(null) schreibt das Wort „null“ in die Seite; leere Bausteine müssen herausgefiltert werden."""
        from pathlib import Path
        html = (Path(__file__).resolve().parent.parent / "phosphor" / "gui_static" / "index.html").read_text(encoding="utf-8")
        self.assertIn("m.replaceChildren(...[].concat(v()).filter(x => x != null && x !== false))", html)


if __name__ == "__main__":
    unittest.main()
