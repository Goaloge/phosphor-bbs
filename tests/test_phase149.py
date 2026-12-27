"""DOSBox-Fenster zum Einrichten: ohne eigene Anzeige die Desktop-Sitzung des Rechners nehmen."""
import tempfile
import unittest
from pathlib import Path

from phosphor.door_install import desktop_env


class DesktopEnvTests(unittest.TestCase):
    def test_own_display_and_mac_stay_as_they_are(self):
        self.assertEqual(desktop_env({"DISPLAY": "localhost:10"}, "linux"), {"DISPLAY": "localhost:10"})
        self.assertEqual(desktop_env({}, "darwin"), {})

    def test_uses_the_desktop_session(self):
        run = Path(tempfile.mkdtemp())
        (run / "wayland-0").write_text("")
        (run / "wayland-0.lock").write_text("")
        (run / ".Xauthority").write_text("")
        env = desktop_env({}, "linux", str(run), str(run))
        self.assertEqual((env["WAYLAND_DISPLAY"], env["DISPLAY"], env["XDG_RUNTIME_DIR"]), ("wayland-0", ":0", str(run)))
        self.assertEqual(env["XAUTHORITY"], str(run / ".Xauthority"))

    def test_without_a_desktop_it_says_so(self):
        with self.assertRaises(ValueError):
            desktop_env({}, "linux", tempfile.mkdtemp())


if __name__ == "__main__":
    unittest.main()
