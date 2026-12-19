"""0.71.0: Plugin-API 1 (Pakete, Call, api.bbs, Ereignisse, Installation)."""
import asyncio
import base64
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from phosphor import pluginpkg
from phosphor.config import Config
from phosphor.gui_admin import Data
from phosphor.plugins import ACTIONS

from test_phase5a import Base

MAIN = '''from . import helper

seen = []


def setup(api):
    seen.clear()

    @api.action("show")
    async def show(call, arg):
        await call.say("demo.hello", who=call.user.handle)
        await call.write(call.clean("a|12b\\x1b[2J"))

    api.menu_item("main", "M", "demo.title", "demo.show")

    @api.on("login")
    def login(call):
        seen.append(("login", call.user.handle, hasattr(call.user, "pw_hash")))

    @api.on("netmail_received")
    def netmail(to_user, subject):
        seen.append(("netmail", to_user, subject))

    @api.every(seconds=1)
    def tick():
        seen.append("tick")

    api.demo = (seen, helper.VALUE)
'''


def make(folder: Path, name="demo", api=1, **extra):
    d = folder / name
    (d / "lang").mkdir(parents=True)
    manifest = {"name": name, "api": api, "version": "1.0.0", "author": "t", "license": "MIT", "description": "d",
                "settings": [{"key": "place", "type": "text", "default": "Berlin"}, {"key": "token", "type": "secret"}]}
    manifest.update(extra)
    (d / "plugin.json").write_text(json.dumps(manifest))
    (d / "main.py").write_text(MAIN)
    (d / "helper.py").write_text("VALUE = 42\n")
    for lang in ("de", "en"):
        (d / "lang" / (lang + ".json")).write_text(json.dumps({name + ".title": "Demo", name + ".hello": "HELLO {who}"}))
    return d


class PackageTests(Base):
    config_kw = {"plugins_enabled": ["demo", "future"]}

    async def asyncTearDown(self):
        await super().asyncTearDown()
        for name in [n for n in ACTIONS if n.startswith("demo.")]:        # ACTIONS gilt für den ganzen Testlauf
            del ACTIONS[name]

    def prepare(self):
        make(self.base / "plugins")
        make(self.base / "plugins", "future", api=2)

    async def test_load_events_and_bbs(self):
        pm = self.server.plugins
        self.assertIn("future", pm.errors)
        api = pm.loaded["demo"]
        seen, value = api.demo
        self.assertEqual(value, 42)
        self.assertEqual(api.settings["place"], "Berlin")
        self.assertIn("demo.show", ACTIONS)
        self.assertTrue(api.notes)                                   # Taste M ist belegt: Hinweis statt Fehler
        self.assertEqual(pluginpkg.actions(self.base, ["demo"]), {"demo.show": "demo"})   # für den Menü-Editor
        c = await self.telnet_login("alice")
        await asyncio.sleep(1.3)
        self.assertIn(("login", "alice", False), seen)
        self.assertIn("tick", seen)
        pm.post("netmail_received", to_user="alice", subject="hi")
        await asyncio.sleep(0.1)
        self.assertIn(("netmail", "alice", "hi"), seen)
        c.w.close()

        bbs = api.bbs
        self.assertEqual(bbs.users.find("alice").handle, "alice")
        self.assertFalse(hasattr(bbs.users.get(self.alice), "pw_hash"))
        local = self.db.create_area("loc", "Local")
        echo = self.db.create_area("net", "Net")
        self.db.conn.execute("UPDATE msg_areas SET echotag='X.TEST' WHERE id=?", (echo,))
        closed = self.db.create_area("top", "Top")
        self.db.conn.execute("UPDATE msg_areas SET write_level=200 WHERE id=?", (closed,))
        self.assertTrue(bbs.areas.post("loc", self.alice, "s", "body"))
        for area in (echo, closed):
            with self.assertRaises(PermissionError):
                bbs.areas.post(area, self.alice, "s", "body")
        api.network_allowed = True
        self.assertTrue(bbs.areas.post(echo, self.alice, "s", "body"))
        bbs.mail.send(self.alice, self.sysop, "x", "y")
        bbs.oneliners.add(self.alice, "hallo")
        self.assertIsInstance(bbs.files.areas(self.alice), list)
        self.assertTrue(local)


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name) / "bbs"
        Config().save(self.base / "config" / "bbs.json")
        self.data = Data(self.base)

    def tearDown(self):
        self.tmp.cleanup()

    def zip64(self, files):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for n, c in files.items():
                z.writestr(n, c)
        return base64.b64encode(buf.getvalue()).decode()

    def test_pack_install_configure_remove(self):
        src = Path(self.tmp.name) / "src"
        src.mkdir()
        demo = make(src)
        self.assertEqual(pluginpkg.check(demo), [])
        archive = pluginpkg.pack(demo, src)
        self.data.write("plugin_install", {"data": base64.b64encode(archive.read_bytes()).decode()})
        row = [p for p in self.data.read("plugins", {})["plugins"] if p["name"] == "demo"][0]
        self.assertEqual((row["enabled"], row["builtin"]), (False, False))
        self.data.write("plugin_enable", {"name": "demo", "on": True})
        self.data.write("plugin_settings", {"name": "demo", "values": {"place": "Köln", "token": "geheim"}, "network": True})
        self.data.write("plugin_settings", {"name": "demo", "values": {"token": ""}, "network": True})
        cfg = Config.load(self.base / "config" / "bbs.json")
        self.assertEqual((cfg.plugins["demo"]["token"], cfg.plugins["demo"]["place"]), ("geheim", "Köln"))
        self.assertNotIn("geheim", json.dumps(self.data.read("plugins", {})))
        self.data.write("plugin_remove", {"name": "demo"})
        self.assertNotIn("demo", Config.load(self.base / "config" / "bbs.json").plugins_enabled)
        with self.assertRaises(ValueError):
            self.data.write("plugin_remove", {"name": "hello"})

    def test_bad_archives_are_refused(self):
        manifest = json.dumps({"name": "evil", "api": 1})
        for files in ({"../x.py": "", "plugin.json": manifest, "main.py": ""}, {"/abs": "", "plugin.json": manifest, "main.py": ""},
                      {"main.py": ""}, {"plugin.json": json.dumps({"name": "../e", "api": 1}), "main.py": ""}):
            with self.assertRaises(ValueError):
                self.data.write("plugin_install", {"data": self.zip64(files)})
        self.assertFalse((self.base / "plugins" / "evil").exists())

    def test_builtin_examples_pass_the_check(self):
        for name in ("hello", "quote"):
            self.assertEqual(pluginpkg.check(pluginpkg.BUILTIN_DIR / name), [], name)


if __name__ == "__main__":
    unittest.main()
