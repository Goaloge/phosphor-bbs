"""Info-Texte: beim Login anzeigen, Häufigkeit, Stufe, Zeitraum und die Seite in der Oberfläche."""
import json
import unittest

import test_phase2
from phosphor import infotexts
from phosphor.gui_admin import Data


def item(**kw):
    base = {"title": "Hinweis", "text": "Wartung am Sonntag", "art": "", "active": True, "when": "once", "min_level": 0,
            "from": "", "to": ""}
    base.update(kw)
    return base


class InfoRuleTests(unittest.TestCase):
    def test_clean_visible_and_due(self):
        a, b = infotexts.clean([item(), item(title="Zwei", when="daily", min_level=50)])
        self.assertEqual((a["id"], b["id"]), (1, 2))
        self.assertTrue(infotexts.visible(a, 10, "2026-12-20"))
        self.assertFalse(infotexts.visible(b, 10, "2026-12-20"))
        self.assertFalse(infotexts.visible(dict(a, **{"from": "2027-01-01"}), 10, "2026-12-20"))
        self.assertFalse(infotexts.visible(dict(a, to="2026-12-19"), 10, "2026-12-20"))
        self.assertFalse(infotexts.visible(dict(a, active=False), 10, "2026-12-20"))
        seen = {1: (infotexts.stamp(a), "2026-12-19"), 2: (infotexts.stamp(b), "2026-12-19")}
        self.assertFalse(infotexts.due(a, seen, "2026-12-20"))
        self.assertTrue(infotexts.due(b, seen, "2026-12-20"))
        self.assertTrue(infotexts.due(dict(a, text="neu"), seen, "2026-12-20"))
        for bad in (item(title=""), item(text=""), item(art="../x.ans"), item(when="nie"), item(to="morgen")):
            self.assertRaises(ValueError, infotexts.clean, [bad])


class InfoLoginTests(test_phase2.Phase2Tests):
    async def test_shown_at_login_only_once(self):
        base = self.server.base_dir
        (base / "config").mkdir(parents=True, exist_ok=True)
        self.server.config.save(base / "config" / "bbs.json")
        gui = Data(base)
        gui.write("infotexts_save", {"items": [item()]})
        self.assertIn("lines", gui.write("infotexts_preview", {"text": "|12rot", "art": ""}))
        self.assertIn("welcome.de.ans", gui.read("infotexts", {})["files"])
        c = await self.login("alice", before="Wartung am Sonntag")
        c.send(" ")
        await c.expect("press any key")                        # die übliche Pause nach der Anmeldung
        await self.to_main(c)
        seen = self.db.info_seen(self.alice)
        self.assertEqual(list(seen), [1])


for _name in dir(test_phase2.Phase2Tests):                      # die geerbten Tests laufen in ihrer eigenen Datei
    if _name.startswith("test_") and _name not in InfoLoginTests.__dict__:
        setattr(InfoLoginTests, _name, None)

if __name__ == "__main__":
    unittest.main()
