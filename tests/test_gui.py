"""Tests der Steuer-Oberfläche (phosphor.gui): Prüfung der Eingaben, Sicherheit der HTTP-Schnittstelle,
Einrichten, Starten und Stoppen der BBS als echter Unterprozess."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import json
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import gui
from phosphor.config import Config

import os
os.environ["PHOSPHOR_NO_UPDATE_CHECK"] = "1"      # Tests fragen nicht bei GitHub nach


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class ValidationTests(unittest.TestCase):
    def test_valid_values_are_converted(self):
        cfg = gui.validate_config({"port": "2400", "daily_minutes": 30, "allow_new_users": False,
                                   "plugins_enabled": "hello, quote", "backup_time": "02:15",
                                   "languages": ["de"], "default_lang": "de"}, Config())
        self.assertEqual((cfg.port, cfg.daily_minutes, cfg.allow_new_users), (2400, 30, False))
        self.assertEqual(cfg.plugins_enabled, ["hello", "quote"])
        self.assertEqual(cfg.languages, ["de"])

    def test_untouched_fields_stay(self):
        base = Config(bbs_name="Alt", plugins={"x": {"a": 1}})
        cfg = gui.validate_config({"daily_minutes": 10}, base)
        self.assertEqual(cfg.bbs_name, "Alt")
        self.assertEqual(cfg.plugins, {"x": {"a": 1}})                  # nicht sichtbare Einstellungen bleiben

    def test_every_error_is_reported(self):
        with self.assertRaises(gui.ValidationError) as cm:
            gui.validate_config({"port": "abc", "tls_port": 70000, "backup_time": "25:00", "qwk_id": "abc",
                                 "relay_from": "kein-mail", "bbs_name": "", "allow_new_users": "ja",
                                 "new_user_level": 300, "theme": "../x", "languages": [], "plugins_enabled": "a b/c"},
                                Config())
        self.assertEqual(set(cm.exception.errors), {"port", "tls_port", "backup_time", "qwk_id", "relay_from",
                                                    "bbs_name", "allow_new_users", "new_user_level", "theme",
                                                    "languages", "plugins_enabled"})

    def test_control_characters_and_bool_as_number_rejected(self):
        for bad in ({"bbs_name": "A\nB"}, {"port": True}, {"scan_command": "x\x00"}):
            with self.assertRaises(gui.ValidationError):
                gui.validate_config(bad, Config())

    def test_duplicate_ports_and_language_consistency(self):
        with self.assertRaises(gui.ValidationError) as cm:
            gui.validate_config({"port": 2400, "ssh_port": 2400}, Config())
        self.assertIn("ssh_port", cm.exception.errors)
        with self.assertRaises(gui.ValidationError) as cm:
            gui.validate_config({"languages": ["en"], "default_lang": "de"}, Config())
        self.assertIn("default_lang", cm.exception.errors)

    def test_zero_means_off_and_does_not_collide(self):
        cfg = gui.validate_config({"tls_port": 0, "ssh_port": 0, "web_port": 0}, Config())
        self.assertEqual((cfg.tls_port, cfg.ssh_port, cfg.web_port), (0, 0, 0))

    def test_every_config_field_has_a_description_or_is_a_known_extra(self):
        from dataclasses import fields
        described = set(gui.FIELDS)
        extra = {"plugins"}                                              # Wörterbuch, nur per Datei
        missing = {f.name for f in fields(Config)} - described - extra
        self.assertEqual(missing, set(), "Einstellungen ohne Eintrag in der Oberfläche")
        self.assertFalse(described - {f.name for f in fields(Config)}, "Eintrag ohne Einstellung")

    def test_doors_and_ftn_validation(self):
        gui.validate_doors('[{"key":"A1","name":"x","command":["a"]}]')
        for bad in ("{}", "[1]", '[{"key":"!","name":"x","command":["a"]}]', '[{"key":"A","command":["a"]}]',
                    '[{"key":"A","name":"x","command":[]}]', "[oops"):
            with self.assertRaises(ValueError):
                gui.validate_doors(bad)
        gui.validate_ftn('{"enabled": false, "address": "2:240/1", "links": []}')
        for bad in ("[]", '{"links":[{"address":"x"}]}', "{x", '{"address":"murks"}'):
            with self.assertRaises(ValueError):
                gui.validate_ftn(bad)

    def test_tail_and_atomic_write(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "a" / "x.json"
            gui.atomic_write(p, "eins")
            gui.atomic_write(p, "zwei")
            self.assertEqual(p.read_text(), "zwei")
            self.assertEqual(p.with_suffix(".json.bak").read_text(), "eins")
            self.assertEqual([f.name for f in p.parent.iterdir() if f.name.endswith(".tmp")], [])
            log = Path(td) / "l.log"
            log.write_text("\n".join(str(i) for i in range(500)))
            self.assertEqual(gui.tail(log, 3), "497\n498\n499")
            self.assertEqual(gui.tail(Path(td) / "fehlt"), "")


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls.tmp.name) / "inst"
        cls.token = "tok" * 8
        cls.state = gui.GuiState(cls.base, cls.token, 0)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), lambda *a, **k: None)
        cls.state.port = cls.httpd.server_address[1]
        cls.httpd.RequestHandlerClass = gui.make_handler(cls.state)
        cls.httpd.daemon_threads = True
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.url = "http://127.0.0.1:%d" % cls.state.port

    @classmethod
    def tearDownClass(cls):
        cls.state.bbs.stop()
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.tmp.cleanup()

    def call(self, path, body=None, token=True, headers=None):
        h = dict(headers or {})
        if token:
            h["X-Token"] = self.token
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(self.url + path, data=data, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.loads(r.read() or b"{}") if "json" in r.headers.get("Content-Type", "") else r.read()
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    # -- Sicherheit
    def test_01_requires_token_host_and_origin(self):
        self.assertEqual(self.call("/api/state", token=False)[0], 401)
        self.assertEqual(self.call("/api/state", headers={"X-Token": "falsch"}, token=False)[0], 401)
        self.assertEqual(self.call("/api/state", headers={"Host": "evil.example"})[0], 403)         # DNS-Rebinding
        self.assertEqual(self.call("/api/start", {}, headers={"Origin": "http://evil.example"})[0], 403)
        code, _ = self.call("/api/start", None)                                                       # GET statt POST
        self.assertEqual(code, 404)
        req = urllib.request.Request(self.url + "/api/config", data=b"{}", method="POST",
                                     headers={"X-Token": self.token, "Content-Type": "text/plain"})
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req)
        self.assertEqual(cm.exception.code, 400)

    def test_02_page_served_with_token_only(self):
        with urllib.request.urlopen(self.url + "/?t=" + self.token) as r:
            self.assertIn(b"Phosphor BBS", r.read())
            self.assertIn("frame-ancestors 'none'", r.headers["Content-Security-Policy"])
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(self.url + "/")
        self.assertEqual(cm.exception.code, 401)

    # -- Einrichtung
    def test_03_setup_flow(self):
        code, st = self.call("/api/state")
        self.assertFalse(st["initialised"])
        self.assertEqual(code, 200)
        self.assertEqual(self.call("/api/init", {"password": "kurz"})[0], 400)
        self.assertEqual(self.call("/api/start", {})[0], 400)                    # ohne Einrichtung kein Start
        code, r = self.call("/api/init", {"bbs_name": "Testbox", "sysop_name": "Chef", "password": "geheim1234"})
        self.assertEqual(code, 200, r)
        self.assertEqual(self.call("/api/init", {"password": "geheim1234"})[0], 400)    # nur einmal
        _, st = self.call("/api/state")
        self.assertTrue(st["initialised"])
        self.assertEqual((st["values"]["bbs_name"], st["values"]["sysop_name"]), ("Testbox", "Chef"))
        from phosphor.db import Database
        db = Database(self.base / "data" / "bbs.db")
        self.assertIsNotNone(db.get_user_by_handle("Chef"))
        db.close()

    def test_04_config_save_and_errors(self):
        port = free_port()
        code, r = self.call("/api/config", {"values": {"port": port, "daily_minutes": 45}})
        self.assertEqual(code, 200, r)
        self.assertEqual(Config.load(self.state.cfg_path).daily_minutes, 45)
        code, r = self.call("/api/config", {"values": {"port": "x", "backup_time": "99:99"}})
        self.assertEqual(code, 422)
        self.assertEqual(set(r["fields"]), {"port", "backup_time"})
        self.assertEqual(Config.load(self.state.cfg_path).port, port)                 # nichts Halbes gespeichert

    def test_05_files(self):
        self.assertEqual(self.call("/api/file?name=doors")[1]["file"], "doors.json")
        self.assertEqual(self.call("/api/file?name=../etc")[0], 400)
        code, r = self.call("/api/file", {"name": "doors", "text": '[{"key":"X","name":"n","command":["a"]}]'})
        self.assertEqual(code, 200, r)
        self.assertEqual(self.call("/api/file", {"name": "doors", "text": "kaputt"})[0], 400)
        self.assertIn('"key": "X"', (self.base / "config" / "doors.json").read_text())        # alte Datei bleibt
        self.assertEqual(self.call("/api/file", {"name": "bbs", "text": "{}"})[0], 400)       # nur bekannte Dateien

    def test_06_start_stop_and_connect(self):
        port = free_port()
        self.assertEqual(self.call("/api/config", {"values": {"port": port, "host": "127.0.0.1"}})[0], 200)
        code, r = self.call("/api/start", {})
        self.assertEqual(code, 200, r)
        self.assertTrue(r["status"]["running"])
        self.assertEqual(self.call("/api/start", {})[0], 400)                          # läuft schon
        banner = b""
        for _ in range(30):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=3) as s:
                    time.sleep(0.8)
                    banner = s.recv(2000)
                break
            except OSError:
                time.sleep(0.3)
        self.assertIn(b"Sprache", banner)
        self.assertEqual(self.call("/api/passwd", {"handle": "Chef", "password": "neuespass1"})[0], 400)  # nur gestoppt
        self.assertTrue(self.call("/api/state")[1]["status"]["running"])
        code, r = self.call("/api/stop", {})
        self.assertEqual(code, 200)
        self.assertFalse(r["status"]["running"])
        self.assertFalse((self.base / "data" / "gui.pid").exists())
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
        self.assertIn("Beendet", (self.base / "data" / "logs" / "run.out").read_text())     # sauber beendet

    def test_07_busy_port_blocks_start(self):
        blocker = socket.socket()
        blocker.bind(("127.0.0.1", 0))
        blocker.listen(1)
        try:
            port = blocker.getsockname()[1]
            self.assertEqual(self.call("/api/config", {"values": {"port": port, "host": "127.0.0.1"}})[0], 200)
            code, r = self.call("/api/start", {})
            self.assertEqual(code, 400)
            self.assertIn(str(port), r["error"])
            self.assertFalse(self.call("/api/state")[1]["status"]["running"])
        finally:
            blocker.close()

    def test_08_passwd_backup_and_adopting_a_running_bbs(self):
        port = free_port()
        self.call("/api/config", {"values": {"port": port, "host": "127.0.0.1"}})
        self.assertEqual(self.call("/api/passwd", {"handle": "Chef", "password": "neuespass1"})[0], 200)
        self.assertEqual(self.call("/api/passwd", {"handle": "Chef", "password": "x"})[0], 400)        # zu kurz
        self.assertEqual(self.call("/api/passwd", {"handle": "Gibtsnicht", "password": "neuespass1"})[0], 400)
        code, r = self.call("/api/backup", {})
        self.assertEqual(code, 200, r)
        self.assertTrue(list((self.base / "data" / "backups").glob("*.tar.gz")))
        self.assertEqual(self.call("/api/start", {})[0], 200)
        # Eine zweite Oberfläche (neuer Prozesszustand) findet die laufende BBS über die PID-Datei wieder.
        other = gui.BBSProcess(self.base)
        self.assertTrue(other.status()["running"])
        self.assertFalse(other.stop()["running"])
        self.assertFalse(self.call("/api/state")[1]["status"]["running"])
        self.state.bbs.proc = None


if __name__ == "__main__":
    unittest.main()
