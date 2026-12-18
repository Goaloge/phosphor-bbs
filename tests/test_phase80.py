"""Einrichtungsassistent, Verknüpfungen, Tunnel zur BBS auf dem Pi, Paket-Inhalt."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import remote, setup


class SetupTests(unittest.TestCase):
    def test_shortcut_files(self):
        with tempfile.TemporaryDirectory() as d:
            home, base = Path(d), Path(d) / "bbs"
            (home / "Desktop").mkdir()
            with mock.patch.object(sys, "platform", "linux"), mock.patch.object(setup.os, "name", "posix"):
                made = setup.create_shortcuts(base, home)
            names = sorted(p.name for p in made)
            self.assertEqual(names, ["Phosphor BBS.desktop", "phosphor-bbs.desktop"])
            text = made[0].read_text(encoding="utf-8")
            self.assertIn("-m phosphor app --dir", text)
            self.assertIn(str(base), text)
            with mock.patch.object(sys, "platform", "darwin"):
                (mac,) = setup.create_shortcuts(base, home)
            self.assertEqual(mac.name, "Phosphor BBS.command")
            self.assertTrue(mac.stat().st_mode & 0o100)
            self.assertIn("phosphor app", mac.read_text(encoding="utf-8"))

    def test_windows_script_quotes(self):
        script = setup.windows_shortcut_script(Path("C:/Users/o'neil/Desktop/Phosphor BBS.lnk"), Path("C:/bbs"))
        self.assertIn("o''neil", script)
        self.assertIn("-m phosphor app --dir", script)

    def test_service_unit(self):
        unit = setup.service_unit(Path("/home/pi/bbs"), "pi")
        for part in ("User=pi", "-m phosphor run --dir /home/pi/bbs", "WantedBy=multi-user.target", "Restart=on-failure"):
            self.assertIn(part, unit)

    def test_extras_use_apt_where_pip_is_locked(self):
        calls = []
        fake = mock.Mock(returncode=0)
        with mock.patch.object(sys, "platform", "linux"), mock.patch.object(setup, "externally_managed", return_value=True), \
                mock.patch.object(setup.shutil, "which", return_value="/usr/bin/x"), \
                mock.patch.object(setup.subprocess, "run", side_effect=lambda cmd, **k: calls.append(cmd) or fake):
            self.assertTrue(setup.install_package("asyncssh", "asyncssh>=2.14", "python3-asyncssh"))
        self.assertEqual(calls, [["sudo", "apt-get", "install", "-y", "python3-asyncssh"]])
        calls.clear()
        with mock.patch.object(sys, "platform", "darwin"), \
                mock.patch.object(setup.subprocess, "run", side_effect=lambda cmd, **k: calls.append(cmd) or fake):
            setup.install_package("asyncssh", "asyncssh>=2.14", "python3-asyncssh")
        self.assertIn("--user", calls[0])

    def test_setup_creates_instance_and_is_repeatable(self):
        import argparse
        import os
        with tempfile.TemporaryDirectory() as d:
            base = Path(d) / "bbs"
            env = {"PHOSPHOR_SYSOP_PASSWORD": "geheim-genug-123"}
            with mock.patch.dict(os.environ, env), mock.patch("builtins.input", return_value="n"), \
                    mock.patch.object(setup, "extras"), mock.patch.object(setup, "create_shortcuts", return_value=[]):
                self.assertEqual(setup.run(argparse.Namespace(dir=str(base))), 0)
                self.assertTrue((base / "config" / "bbs.json").is_file())
                self.assertTrue((base / "doors" / "spurlos" / "spurlos.py").is_file())
                self.assertEqual(setup.run(argparse.Namespace(dir=str(base))), 0)


class RemoteTests(unittest.TestCase):
    def test_ssh_command(self):
        cmd = remote.ssh_command("tb-303@192.168.178.138", "~/bbs", 8123)
        self.assertEqual(cmd[0], "ssh")
        self.assertIn("8123:127.0.0.1:8123", cmd)
        self.assertIn("tb-303@192.168.178.138", cmd)
        self.assertTrue(cmd[-1].startswith("phosphor gui --dir ~/bbs --port 8123 --no-browser"))
        self.assertIn("'/srv/meine bbs'", remote.ssh_command("a@b", "/srv/meine bbs", 1)[-1])

    def test_url_is_found_in_output(self):
        line = "  Adresse: http://127.0.0.1:8123/?t=abcDEF_-123\n"
        self.assertEqual(remote.URL.search(line).group(0), "http://127.0.0.1:8123/?t=abcDEF_-123")


class PackageTests(unittest.TestCase):
    def test_release_has_launchers(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
        import make_release
        root = make_release.ROOT
        for system, names in make_release.EXTRA.items():
            for name in names:
                self.assertTrue((root / name).exists(), "%s fehlt für %s" % (name, system))


if __name__ == "__main__":
    unittest.main()
