"""0.71.3: Aktionen von Plugins im Menü-Editor und in menucheck, ohne dass die Oberfläche Plugin-Code ausführt."""
import json
import tempfile
import unittest
from pathlib import Path

from phosphor import pluginpkg
from phosphor.config import Config
from phosphor.gui_menus import MenuStore
from phosphor.menus import ACTIONS, check_menus
from phosphor.theme import Theme

ACTION = "zzz.show"


class PluginActionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        (self.base / "plugins" / "zzz").mkdir(parents=True)
        (self.base / "plugins" / "zzz" / "plugin.json").write_text(json.dumps({"name": "zzz", "api": 1, "title": "Zett"}))
        # Würde die Oberfläche Plugin-Code ausführen, fiele das hier auf.
        (self.base / "plugins" / "zzz" / "main.py").write_text("raise RuntimeError('Plugin-Code ausgeführt')\n")
        (self.base / "config").mkdir()
        self.enable(["zzz"])
        (self.base / "data").mkdir()
        (self.base / "data" / "plugins_status.json").write_text(json.dumps(
            {"zzz": {"ok": True, "notes": [], "actions": [ACTION, "quit", "other.x"]}}))
        self.store = MenuStore(self.base)

    def enable(self, names):
        Config(plugins_enabled=names).save(self.base / "config" / "bbs.json")

    def save_main(self, key="9", action=ACTION):
        menu = self.store.menu("main")
        items = [i for i in menu["items"] if i["actions"] != ACTION]
        items.insert(0, {"key": key, "text": {l: "Zett" for l in menu["languages"]}, "actions": action})
        return self.store.menu_save("main", menu["title"], items, title_key=menu["title_key"])

    def test_only_own_actions_of_enabled_plugins(self):
        self.assertEqual(pluginpkg.actions(self.base, ["zzz"]), {ACTION: "zzz"})
        self.assertEqual(pluginpkg.actions(self.base, []), {})

    def test_editor_offers_and_saves(self):
        data = self.store.menus()
        self.assertIn(ACTION, data["actions"])
        entry = [e for e in data["catalog"] if e["name"] == ACTION]
        self.assertEqual([(e["group"], "Zett" in e["text"]) for e in entry], [("Plugins", True)])
        self.assertTrue(self.save_main()["ok"])
        self.assertNotIn(ACTION, ACTIONS)
        with self.assertRaisesRegex(ValueError, "gibt es nicht"):
            self.save_main(action="zzz.nix")

    def test_disabled_plugin_does_not_block_saving(self):
        self.save_main()
        self.enable([])
        self.assertNotIn(ACTION, self.store.menus()["actions"])
        self.assertTrue(self.save_main(key="8")["ok"])
        theme = Theme(self.base, "default")
        tables = {l: theme._lang[l] for l in ("de", "en")}
        self.assertTrue(any(ACTION in p for p in check_menus(theme.menus(), tables)))
        self.assertEqual(check_menus(theme.menus(), tables, {ACTION}), [])

    def test_automatic_item_gives_way_to_own_one(self):
        item = {"key": "U", "text": "zzz.title", "action": ACTION}
        theme = Theme(self.base, "default")
        theme.add_menu_item("main", dict(item))
        keys = lambda t: [i["key"] for i in t.menus()["main"]["items"] if i.get("action", i.get("actions")) == ACTION]
        self.assertEqual(keys(theme), ["U"])
        self.save_main()
        theme = theme.reload()
        self.assertEqual(keys(theme), ["9"])
        (self.base / "themes" / "default" / "menus.json").unlink()      # eigener Punkt wieder weg
        self.assertEqual(keys(theme.reload()), ["U"])

    def test_automatic_items_in_two_menus_stay(self):
        theme = Theme(self.base, "default")
        other = next(m for m in theme.menus() if m != "main" and theme.menus()[m].get("items"))
        for menu in ("main", other):
            theme.add_menu_item(menu, {"key": "~", "text": "zzz.title", "action": ACTION})
            self.assertEqual(theme.menus()[menu]["items"].count({"key": "~", "text": "zzz.title", "action": ACTION}), 1)


if __name__ == "__main__":
    unittest.main()
