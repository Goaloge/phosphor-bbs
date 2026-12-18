"""Übersicht der GUI, Wer ist online und Trennen über den Datei-Kanal (control.py) sowie der App-Start (feste Ports, Befehl `app`)."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import control, gui, gui_overview, server as server_mod
from phosphor.config import Config
from phosphor.gui_admin import Data
from test_phase29 import make_instance
from test_phase5a import Base

import os
os.environ["PHOSPHOR_NO_UPDATE_CHECK"] = "1"      # Tests fragen nicht bei GitHub nach


class Mixin:
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = make_instance(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()


class OnlineFileTests(Mixin, unittest.TestCase):
    def write(self, **kw):
        data = {"pid": os.getpid(), "updated": time.time(), "nodes": [{"node": 1, "handle": "alice", "level": 10}]}
        data.update(kw)
        control.online_path(self.base).parent.mkdir(parents=True, exist_ok=True)
        control.online_path(self.base).write_text(json.dumps(data), encoding="utf-8")

    def test_no_file_means_not_running(self):
        r = control.read_online(self.base)
        self.assertFalse(r["running"])
        self.assertEqual(r["nodes"], [])

    def test_fresh_file_is_running(self):
        self.write()
        r = control.read_online(self.base)
        self.assertTrue(r["running"])
        self.assertEqual(r["nodes"][0]["handle"], "alice")
        self.assertEqual(r["pid"], os.getpid())                           # die Übersicht nennt den Prozess, wenn die BBS außerhalb der Oberfläche läuft

    def test_stale_file_is_not_running(self):
        self.write(updated=time.time() - 60)
        r = control.read_online(self.base)
        self.assertFalse(r["running"])
        self.assertEqual(r["nodes"], [])

    def test_a_file_from_the_future_is_not_trusted(self):
        self.write(updated=time.time() + 3600)
        self.assertFalse(control.read_online(self.base)["running"])

    def test_dead_process_is_not_running(self):
        self.write(pid=2 ** 22 + 12345)
        if os.name == "nt":
            self.skipTest("Prozessprüfung nur unter macOS/Linux")
        self.assertFalse(control.read_online(self.base)["running"])

    def test_broken_files_are_ignored(self):
        for text in ("", "nicht json", "[]", '{"updated": "x", "nodes": 5}', '{"pid": 1}'):
            control.online_path(self.base).parent.mkdir(parents=True, exist_ok=True)
            control.online_path(self.base).write_text(text, encoding="utf-8")
            self.assertFalse(control.read_online(self.base)["running"], text)

    def test_non_dict_nodes_are_dropped(self):
        self.write(nodes=[1, "x", {"node": 2, "handle": None}])
        self.assertEqual(control.read_online(self.base)["nodes"], [{"node": 2, "handle": None}])


class KickRequestTests(Mixin, unittest.TestCase):
    def online(self, nodes, **kw):
        control.online_path(self.base).parent.mkdir(parents=True, exist_ok=True)
        data = {"pid": os.getpid(), "updated": time.time(), "nodes": nodes}
        data.update(kw)
        control.online_path(self.base).write_text(json.dumps(data), encoding="utf-8")

    def files(self):
        d = control.control_dir(self.base)
        return sorted(p.name for p in d.glob("*")) if d.exists() else []

    def test_request_is_written_for_a_connected_caller(self):
        self.online([{"node": 3, "handle": "bob"}])
        msg = control.request_kick(self.base, 3, "bob")
        self.assertIn("angefordert", msg)
        names = self.files()
        self.assertEqual(len(names), 1)
        self.assertRegex(names[0], control.KICK_FILE)
        data = json.loads((control.control_dir(self.base) / names[0]).read_text())
        self.assertEqual((data["node"], data["handle"]), (3, "bob"))

    def test_caller_who_is_not_logged_in_can_be_kicked(self):
        self.online([{"node": 2, "handle": None}])
        control.request_kick(self.base, 2, None)
        self.assertEqual(len(self.files()), 1)

    def test_refused_when_bbs_is_not_running(self):
        with self.assertRaises(ValueError):
            control.request_kick(self.base, 1, "alice")
        self.assertEqual(self.files(), [])

    def test_refused_when_caller_is_gone_or_node_taken_over(self):
        self.online([{"node": 1, "handle": "alice"}])
        for node, handle in ((2, "alice"), (1, "mallory"), (1, None)):
            with self.assertRaises(ValueError):
                control.request_kick(self.base, node, handle)
        self.assertEqual(self.files(), [])

    def test_bad_arguments_are_rejected(self):
        self.online([{"node": 1, "handle": "alice"}])
        for node, handle in ((None, "alice"), ("1", "alice"), (True, "alice"), (1, 5), (1, "x" * 61)):
            with self.assertRaises(ValueError, msg=repr((node, handle))):
                control.request_kick(self.base, node, handle)

    def test_data_layer_kick_goes_through_and_is_audited(self):
        self.online([{"node": 1, "handle": "alice"}])
        d = Data(self.base)
        self.assertIn("kick", Data.WRITES)
        r = d.write("kick", {"node": 1, "handle": "alice"})
        self.assertTrue(r["ok"])
        self.assertEqual(len(self.files()), 1)
        log = (self.base / "data" / "logs" / "audit.log").read_text(encoding="utf-8")
        self.assertIn("[GUI] requested disconnect of node 1 (alice)", log)

    def test_data_layer_online_and_overview_are_reads(self):
        self.assertIn("online", Data.READS)
        self.assertIn("overview", Data.READS)
        self.assertFalse(Data(self.base).read("online", {})["running"])


class OverviewTests(Mixin, unittest.TestCase):
    def test_counts_and_recent(self):
        o = Data(self.base).read("overview", {})
        self.assertEqual(o["counts"]["users"], 1)
        for k in ("messages", "files", "calls_today", "pending_files", "pending_bbs"):
            self.assertEqual(o["counts"][k], 0)
        self.assertEqual(o["recent"], [])
        self.assertFalse(o["online"]["running"])

    def test_attention_is_sorted_bad_before_warn_before_info(self):
        cfg = Config(email_verify=True, tls_port=2992, host="0.0.0.0")
        out = gui_overview.attention(self.base, cfg, {"pending_files": 2})
        levels = [a["level"] for a in out]
        self.assertEqual(levels, sorted(levels, key=gui_overview.ORDER.get))
        self.assertIn("bad", levels)                                      # TLS an, Zertifikat fehlt
        self.assertIn("warn", levels)                                     # E-Mail-Bestätigung ohne Relay
        self.assertTrue(any("Upload" in a["text"] for a in out))

    def test_relay_warning_only_when_verification_is_on(self):
        text = lambda cfg: " ".join(a["text"] for a in gui_overview.attention(self.base, cfg, {}))      # noqa: E731
        self.assertIn("Mail-Relay", text(Config(email_verify=True)))
        self.assertNotIn("Mail-Relay", text(Config(email_verify=False)))
        self.assertNotIn("Mail-Relay", text(Config(email_verify=True, relay_host="mail.example.org", relay_from="bbs@example.org")))

    def test_backup_age_drives_the_warning(self):
        self.assertIsNone(gui_overview.backup_age_days(self.base))
        d = self.base / "data" / "backups"
        d.mkdir(parents=True, exist_ok=True)
        f = d / "x.tar.gz"
        f.write_bytes(b"x")
        old = time.time() - 10 * 86400
        os.utime(str(f), (old, old))
        self.assertGreater(gui_overview.backup_age_days(self.base), 9)
        out = gui_overview.attention(self.base, Config(), {})
        self.assertTrue(any("Sicherung ist" in a["text"] for a in out))
        os.utime(str(f), None)
        out = gui_overview.attention(self.base, Config(), {})
        self.assertFalse(any("Sicherung" in a["text"] for a in out))

    def test_loopback_host_has_no_cleartext_note(self):
        out = gui_overview.attention(self.base, Config(host="127.0.0.1"), {})
        self.assertFalse(any("Klartext" in a["text"] for a in out))

    def test_pending_counts_come_from_the_database(self):
        from phosphor.db import Database
        db = Database(self.base / "data" / "bbs.db")
        db.conn.execute("INSERT INTO bbs_list(name,host,port,status,created) VALUES('x','x.example.org',23,'pending',1)")
        db.conn.execute("INSERT INTO bbs_list(name,host,port,status,created) VALUES('y','y.example.org',23,'ok',1)")
        db.conn.commit()
        db.close()
        o = Data(self.base).read("overview", {})
        self.assertEqual(o["counts"]["pending_bbs"], 1)
        self.assertTrue(any("BBS-Liste" in a["text"] for a in o["attention"]))


class ServerChannelTests(Base):
    def prepare(self):
        self._old = server_mod.ACCOUNT_CHECK_SECONDS
        server_mod.ACCOUNT_CHECK_SECONDS = 0.05

    async def asyncTearDown(self):
        server_mod.ACCOUNT_CHECK_SECONDS = self._old
        await super().asyncTearDown()

    async def waited(self, fn, timeout=6):
        end = asyncio.get_running_loop().time() + timeout
        while not fn():
            if asyncio.get_running_loop().time() > end:
                self.fail("nicht eingetreten")
            await asyncio.sleep(0.05)

    def nodes(self):
        return control.read_online(self.base)

    async def test_running_server_publishes_who_is_online(self):
        self.assertTrue(self.nodes()["running"])
        self.assertEqual(self.nodes()["nodes"], [])
        c = await self.telnet_login("alice")
        await self.waited(lambda: [n["handle"] for n in self.nodes()["nodes"]] == ["alice"])
        n = self.nodes()["nodes"][0]
        self.assertEqual((n["via"], n["level"]), ("telnet", 10))
        self.assertTrue(n["activity"])                                    # Freitext: Menü-Kennung, „chat“, „door:…“ …
        c.w.close()
        await self.waited(lambda: self.nodes()["nodes"] == [])

    async def test_an_unauthenticated_caller_is_listed_without_a_name(self):
        r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
        await self.waited(lambda: any(n["handle"] is None for n in self.nodes()["nodes"]))
        w.close()

    async def test_stop_removes_the_file(self):
        self.assertTrue(control.online_path(self.base).exists())
        await self.server.stop()
        self.assertFalse(control.online_path(self.base).exists())
        self.assertFalse(self.nodes()["running"])
        await self.server.start()                                        # asyncTearDown stoppt noch einmal

    async def test_gui_kick_disconnects_exactly_that_caller(self):
        a = await self.telnet_login("alice")
        b = await self.telnet_login("sysop")
        await self.waited(lambda: len(self.nodes()["nodes"]) == 2)
        with self.assertLogs("phosphor.audit", level="INFO") as cm:
            Data(self.base).write("kick", {"node": next(n["node"] for n in self.nodes()["nodes"] if n["handle"] == "alice"), "handle": "alice"})
            await self.waited(lambda: [n["handle"] for n in self.nodes()["nodes"]] == ["sysop"])
        self.assertTrue(any("kicked node" in l for l in cm.output))
        self.assertIn("getrennt", await self.drain(a, "disconnected by the sysop"))
        b.send("W\r")                                                    # der andere Anrufer ist unberührt
        await b.expect("Node")

    async def drain(self, c, text):
        end = asyncio.get_running_loop().time() + 6
        while text not in c.buf:
            if asyncio.get_running_loop().time() > end:
                self.fail("kein Abschied: %r" % c.buf[-200:])
            data = await asyncio.wait_for(c.r.read(4096), 6)
            if not data:
                break
            c.buf += data.decode("latin-1") if isinstance(data, bytes) else data
        return "getrennt" if text in c.buf else c.buf

    async def test_request_for_a_changed_node_is_dropped(self):
        a = await self.telnet_login("alice")
        await self.waited(lambda: len(self.nodes()["nodes"]) == 1)
        node = self.nodes()["nodes"][0]["node"]
        d = control.control_dir(self.base)
        d.mkdir(parents=True, exist_ok=True)
        (d / "kick-0123456789abcdef.json").write_text(json.dumps({"node": node, "handle": "mallory", "time": time.time()}))
        await self.waited(lambda: not list(d.glob("*.json")))
        await asyncio.sleep(0.2)
        self.assertEqual([n["handle"] for n in self.nodes()["nodes"]], ["alice"])
        a.w.close()

    async def test_stale_junk_and_foreign_files_are_cleaned_or_ignored(self):
        d = control.control_dir(self.base)
        d.mkdir(parents=True, exist_ok=True)
        (d / "kick-aaaaaaaaaaaaaaaa.json").write_text(json.dumps({"node": 1, "handle": None, "time": time.time() - 3600}))
        (d / "kick-bbbbbbbbbbbbbbbb.json").write_text("kein json")
        (d / "kick-cccccccccccccccc.json").write_text(json.dumps({"node": "1", "handle": None, "time": time.time()}))
        (d / "notes.txt").write_text("bleibt")
        await self.waited(lambda: sorted(p.name for p in d.glob("*")) == ["notes.txt"])
        self.assertTrue(self.nodes()["running"])


class AppStartTests(Mixin, unittest.TestCase):
    def test_preferred_port_is_stable_and_in_range(self):
        a = gui.preferred_port(self.base)
        self.assertEqual(a, gui.preferred_port(self.base))
        self.assertTrue(20000 <= a < 60000)
        other = Path(self.tmp.name) / "other"
        self.assertNotEqual(a, gui.preferred_port(other))

    def test_make_server_returns_the_same_port_after_a_restart(self):
        httpd, state, url = gui.make_server(self.base)
        port = httpd.server_address[1]
        httpd.server_close()
        httpd2, _, url2 = gui.make_server(self.base)
        try:
            self.assertEqual(httpd2.server_address[1], port)
        finally:
            httpd2.server_close()

    def test_make_server_falls_back_when_the_port_is_taken(self):
        httpd, _, _ = gui.make_server(self.base)
        try:
            httpd2, _, _ = gui.make_server(self.base)
            try:
                self.assertNotEqual(httpd2.server_address[1], httpd.server_address[1])
            finally:
                httpd2.server_close()
        finally:
            httpd.server_close()

    def test_app_command_is_registered(self):
        from phosphor import __main__ as main_mod
        import subprocess
        out = subprocess.run([sys.executable, "-m", "phosphor", "--help"], capture_output=True, text=True, timeout=30,
                             cwd=str(Path(__file__).resolve().parent.parent))
        self.assertIn("app", out.stdout)


class PageTests(unittest.TestCase):
    """Die Seite ist eine einzelne HTML-Datei: hier nur die Zusagen, auf die sich Bedienung und App verlassen."""
    html = (Path(__file__).resolve().parent.parent / "phosphor" / "gui_static" / "index.html").read_text(encoding="utf-8")

    def test_no_native_confirm_dialogs_are_left(self):
        import re
        self.assertIsNone(re.search(r"(?<![A-Za-z.])confirm\(", self.html))

    def test_navigation_groups_and_all_tabs(self):
        for tab in ("start", "users", "groups", "areas", "menus", "texts", "polls", "bbs", "config", "ftn", "doors", "log", "tools"):
            self.assertIn('"%s"' % tab, self.html)
        for title in ("Benutzer & Bereiche", "Aussehen", "System"):
            self.assertIn(title, self.html)

    def test_a_bbs_running_outside_the_gui_is_explained(self):
        self.assertIn("nicht von dieser Oberfläche gestartet", self.html)

    def test_keyboard_and_accessibility_hooks(self):
        for needle in ('role:"dialog"', '"aria-modal"', 'aria-live="polite"', 'class="skip"', "aria-current", "tabindex", "prefers-reduced-motion"):
            self.assertIn(needle, self.html, needle)


if __name__ == "__main__":
    unittest.main()
