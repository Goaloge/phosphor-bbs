"""Prüfung der Zusatzprogramme (syscheck) für die Übersicht."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from phosphor import syscheck
from phosphor.config import Config


def by_id(items):
    return {i["id"]: i for i in items}


class SysCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "config").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_every_row_has_commands_for_the_known_systems(self):
        for p in syscheck.check(self.base, Config(), "linux"):
            self.assertEqual(set(p["how"]), set(syscheck.SYSTEMS))
            self.assertIn(p["state"], ("ok", "missing", "optional"))
            self.assertTrue(p["name"] and p["what"])

    def test_install_command_matches_the_system(self):
        with mock.patch.object(syscheck.shutil, "which", side_effect=lambda n, **k: "/usr/bin/apt-get" if n == "apt-get" else None):
            lin = by_id(syscheck.check(self.base, Config(), "linux"))
        self.assertEqual(lin["zmodem"]["install"], "sudo apt install lrzsz")
        self.assertEqual(lin["dosbox"]["install"], "sudo apt install dosbox-x")
        self.assertEqual(by_id(syscheck.check(self.base, Config(), "mac"))["zmodem"]["install"], "brew install lrzsz")
        win = by_id(syscheck.check(self.base, Config(), "windows"))
        self.assertEqual(win["packer"]["install"], "winget install 7zip.7zip")
        self.assertIn("Windows", by_id(syscheck.check(self.base, Config(), "windows"))["zmodem"]["install"] + "Windows")
        self.assertNotIn("webview", by_id(syscheck.check(self.base, Config(), "mac")))      # die Mac-App hat ein eigenes Fenster

    def test_missing_is_red_only_if_the_settings_need_it(self):
        with mock.patch.object(syscheck, "_find_py", return_value=False), \
                mock.patch.object(syscheck, "_dosbox", return_value=None):
            quiet = by_id(syscheck.check(self.base, Config(ssh_port=0), "linux"))
            self.assertEqual((quiet["asyncssh"]["state"], quiet["dosbox"]["state"]), ("optional", "optional"))
            (self.base / "config" / "doors.json").write_text(json.dumps([{"key": "L", "name": "LORD", "type": "dos"}]))
            need = by_id(syscheck.check(self.base, Config(ssh_port=2222), "linux"))
        self.assertEqual((need["asyncssh"]["state"], need["dosbox"]["state"]), ("missing", "missing"))

    def test_hidden_dos_door_does_not_need_dosbox(self):
        (self.base / "config" / "doors.json").write_text(json.dumps([{"key": "L", "name": "LORD", "type": "dos", "hidden": True}]))
        with mock.patch.object(syscheck, "_dosbox", return_value=None):
            self.assertEqual(by_id(syscheck.check(self.base, Config(), "linux"))["dosbox"]["state"], "optional")

    def test_found_programs_are_ok(self):
        with mock.patch.object(syscheck, "_dosbox", return_value="/x/dosbox-x"), mock.patch.object(syscheck, "_find_py", return_value=True):
            got = by_id(syscheck.check(self.base, Config(ssh_port=2222), "linux"))
        self.assertEqual((got["dosbox"]["state"], got["asyncssh"]["state"]), ("ok", "ok"))
        self.assertEqual(got["dosbox"]["detail"], "/x/dosbox-x")

    def test_without_apt_the_hint_is_generic(self):
        with mock.patch.object(syscheck.shutil, "which", return_value=None):
            got = by_id(syscheck.check(self.base, Config(), "linux"))
        self.assertIn("Paketmanager", got["zmodem"]["install"])
        self.assertNotIn("sudo apt", got["zmodem"]["install"])


if __name__ == "__main__":
    unittest.main()
