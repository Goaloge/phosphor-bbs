"""Die Steuer-Oberfläche erkennt eine als systemd-Dienst laufende BBS und steuert sie mit sudo -n systemctl."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import gui, service


def unit_for(base):
    return "[Service]\nUser=pi\nExecStart=/usr/bin/python3 -m phosphor run --dir %s\nRestart=on-failure\n" % base


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve() / "bbs"
        (self.base / "data").mkdir(parents=True)
        self.unit = Path(self.tmp.name) / "phosphor-bbs.service"
        patches = [mock.patch.object(service, "UNIT", self.unit),
                   mock.patch.object(service, "systemctl", return_value="/usr/bin/systemctl")]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_manages_only_its_own_instance(self):
        self.assertFalse(service.manages(self.base))                    # keine Unit-Datei
        self.unit.write_text(unit_for(self.base), encoding="utf-8")
        self.assertTrue(service.manages(self.base))
        self.assertFalse(service.manages(self.base.parent / "andere"))
        self.assertFalse(service.manages(Path(str(self.base) + "2")))   # ein längerer Ordnername ist ein anderer

    def test_sudoers_rule_names_exactly_three_commands(self):
        text = service.sudoers_text("pi")
        line = [x for x in text.splitlines() if not x.startswith("#")][0]
        self.assertTrue(line.startswith("pi ALL=(root) NOPASSWD: "))
        self.assertEqual(line.count("systemctl"), 3)
        for action in ("start", "stop", "restart"):
            self.assertIn("/usr/bin/systemctl %s phosphor-bbs" % action, line)
        self.assertNotIn("*", line)

    def test_control_uses_sudo_without_password(self):
        calls = []
        done = mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch.object(service.subprocess, "run", side_effect=lambda cmd, **k: calls.append(cmd) or done):
            self.assertEqual(service.control("restart"), (True, ""))
        self.assertEqual(calls, [["sudo", "-n", "/usr/bin/systemctl", "restart", "phosphor-bbs"]])
        self.assertFalse(service.control("enable")[0])                  # nur die drei erlaubten Aktionen
        with mock.patch.object(service.subprocess, "run", return_value=mock.Mock(returncode=1, stdout="", stderr="x")):
            ok, message = service.control("stop")
        self.assertFalse(ok)
        self.assertIn("phosphor setup", message)

    def test_gui_sees_the_service_and_restarts_it(self):
        self.unit.write_text(unit_for(self.base), encoding="utf-8")
        bbs = gui.BBSProcess(self.base)
        with mock.patch.object(service, "main_pid", return_value=4242), mock.patch.object(gui, "_pid_alive", return_value=True):
            st = bbs.status()
            self.assertTrue(st["running"])
            self.assertEqual((st["pid"], st.get("service")), (4242, True))
            with mock.patch.object(service, "control", return_value=(True, "")) as control, mock.patch.object(gui.time, "sleep"):
                bbs.restart(mock.Mock())
            control.assert_called_once_with("restart")
        with mock.patch.object(service, "main_pid", return_value=0):
            self.assertFalse(bbs.status()["running"])
            with mock.patch.object(service, "control", return_value=(True, "")) as control, mock.patch.object(gui.time, "sleep"), \
                    mock.patch.object(gui, "port_conflicts") as conflicts:
                bbs.start(mock.Mock())
            control.assert_called_once_with("start")
            conflicts.assert_not_called()                                # kein Portkonflikt-Fehlalarm mehr

    def test_gui_reports_missing_permission(self):
        self.unit.write_text(unit_for(self.base), encoding="utf-8")
        bbs = gui.BBSProcess(self.base)
        with mock.patch.object(service, "main_pid", return_value=0), \
                mock.patch.object(service, "control", return_value=(False, "keine Berechtigung")):
            with self.assertRaises(RuntimeError) as ctx:
                bbs.start(mock.Mock())
        self.assertIn("keine Berechtigung", str(ctx.exception))

    def test_without_service_nothing_changes(self):
        bbs = gui.BBSProcess(self.base)                                  # keine Unit-Datei
        self.assertEqual(bbs.status(), {"running": False, "pid": None, "since": None})


if __name__ == "__main__":
    unittest.main()
