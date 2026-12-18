import json
import random
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ADDON))

import art             # noqa: E402
import engine          # noqa: E402
import social          # noqa: E402
import world           # noqa: E402
import funkstille      # noqa: E402
import install         # noqa: E402
import texts           # noqa: E402


class Clock:
    now = 1_800_000_000.0

    def __call__(self):
        return self.now


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.clock = Clock()
        self.games = []

    def tearDown(self):
        for g in self.games:
            g.close()
        self.tmp.cleanup()

    def game(self, seed=1):
        g = social.Social(self.dir / "f.db", random.Random(seed), self.clock)
        self.games.append(g)
        return g

    def patch(self, g, pid, **values):
        with g._player(pid) as p:
            p.update(values)


class Rules(Base):
    def test_puzzles_are_solvable(self):
        rng = random.Random(3)
        for lang in ("de", "en"):
            for level in (1, 2, 3):
                for _ in range(100):
                    p = engine.make_puzzle(level, lang, rng)
                    self.assertNotEqual(p["cipher"], p["plain"]) if p["kind"] != "mirror" else None
                    self.assertTrue(engine.normalize(p["plain"]))
        self.assertEqual(engine.normalize("Brücke ist offen"), "BRUECKEISTOFFEN")

    def test_new_day_refills_and_pays(self):
        g = self.game()
        g.login("1", "Ada")
        self.patch(g, "1", power=0, relays=2)
        self.assertRaises(engine.GameError, g.scan, "1")
        self.clock.now += 86400
        p, new, income = g.login("1", "Ada")
        self.assertEqual((p["power"], new, income), (20, False, 10))

    def test_signal_and_ghost(self):
        g = self.game()
        g.login("1", "Ada")
        for _ in range(60):
            self.patch(g, "1", power=20)
            kind, _v = g.scan("1")
            if kind == "signal":
                sig = g.player("1")["pending"]
                self.assertEqual(g.answer("1", "falsch")[0], "wrong")
                self.assertEqual(g.answer("1", sig["plain"].lower())[0], "ok")
            elif kind == "ghost":
                target = g.player("1")["pending"]["target"]
                self.assertRaises(engine.GameError, g.scan, "1")
                self.assertEqual(g.tune("1", target)[0], "ok")
            self.assertIsNone(g.player("1")["pending"])

    def test_three_wrong_answers_lose_signal(self):
        g = self.game()
        g.login("1", "Ada")
        self.patch(g, "1", pending=engine.make_puzzle(1, "de", random.Random(1)))
        self.assertEqual([g.answer("1", "x")[0] for _ in range(3)], ["wrong", "wrong", "lost"])

    def test_finale(self):
        g = self.game()
        g.login("1", "Ada")
        self.assertRaises(engine.GameError, g.call_zero, "1", "Morgenrot")
        self.patch(g, "1", relays=5, fragments=12)
        self.assertRaises(engine.GameError, g.call_zero, "1", "Morgenrot")     # Netz reicht noch nicht
        link(g)
        self.assertFalse(g.call_zero("1", "abend"))
        self.assertTrue(g.call_zero("1", "Morgenrot"))
        self.assertTrue(g.ranking()[0]["won"])

    def test_messages_are_sanitized_and_limited(self):
        g = self.game()
        g.login("1", "Ada")
        g.post("1", "\x1b[2Jhallo\x07" + "x" * 90)
        text = g.messages()[0]["text"]
        self.assertNotIn("\x1b", text)
        self.assertLessEqual(len(text), engine.MESSAGE_LEN)
        g.post("1", "b")
        g.post("1", "c")
        self.assertRaises(engine.GameError, g.post, "1", "d")

    def test_parallel_nodes_lose_nothing(self):
        self.game().login("1", "Ada")
        self.patch(self.games[0], "1", power=200, scrap=0)
        errors = []

        def node(n):
            g = social.Social(self.dir / "f.db", random.Random(n), self.clock)
            try:
                g.login(str(n + 10), "N%d" % n)
                for _ in range(25):
                    with g._player("1") as p:
                        p["scrap"] += 1
            except Exception as exc:
                errors.append(exc)
            finally:
                g.close()

        threads = [threading.Thread(target=node, args=(n,)) for n in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(self.games[0].player("1")["scrap"], 150)


class Screens(Base):
    def play(self, lang, keys, encoding="utf8", ansi=True, **state):
        g = self.games[0] if self.games else self.game()
        g.login("1", "Ein-sehr-langer-Name-XY")
        if state:
            self.patch(g, "1", **state)
        chunks = [c.encode("utf-8") for c in keys]
        out = []
        term = funkstille.Terminal(encoding, ansi, lambda: chunks.pop(0) if chunks else b"", out.append)
        try:
            funkstille.UI(term, g, "1", "Ein-sehr-langer-Name-XY", lang).run()
        except funkstille.Quit:
            pass
        return b"".join(out).decode("utf-8")

    def check(self, output):
        for screen in output.split("\x1b[2J\x1b[H"):
            lines = funkstille.ANSI_SEQ.sub("", screen).replace("\b", "").split("\r\n")
            self.assertLessEqual(len(lines), 24, "\n".join(lines))
            for line in lines:
                self.assertLessEqual(len(line), 79, line)

    def test_every_screen_fits(self):
        for lang in ("de", "en"):
            for kind, level in (("morse", 1), ("caesar", 3)):
                puzzle = {"kind": kind, "plain": "LEUCHTTURM", "cipher": " ".join(engine.MORSE[c] for c in "LEUCHTTURM"),
                          "shift": 3, "level": level, "tries": 3}
                out = self.play(lang, [" ", "d", "x\n", "\n", "q"], pending=puzzle, decoder=3, power=20)
                self.check(out)
            out = self.play(lang, [" ", "h", " ", "r", " ", "l", "w", "w", "q", "w", "1", "q", "e", "s",
                                   "Grüße!\n", "q", "b", " ", "q"],
                            fragments=12, relays=8, scrap=5000, pending=None, power=20)
            self.check(out)
            if not self.games[0].linked():
                link(self.games[0])
            out = self.play(lang, [" ", "n", texts.FINAL_WORDS[0] + "\n", " ", "q"],
                            relays=5, fragments=12, won="", power=20, pending=None)
            self.check(out)
            self.assertIn("73", out)
            ghost = {"kind": "ghost", "target": 7, "tries": 2, "level": 1}
            self.check(self.play(lang, [" ", "d", "1\n", "2\n", "q"], pending=ghost))

    def test_ascii_and_plain_terminals(self):
        out = self.play("de", [" ", "h", " ", "q"], encoding="ascii", ansi=False)
        self.assertNotIn("\x1b", out)
        out.encode("ascii")

    def test_typing_keeps_spaces_and_umlauts(self):
        self.play("de", [" ", "e", "s", "Hört mich wer? Grü\x7füße\n", "q", "q"])
        self.assertEqual(self.games[0].messages()[0]["text"], "Hört mich wer? Grüße")

    def test_everything_exists_in_cp437(self):
        for block in (art.TITLE, art.HEADER, art.GHOST, art.RELAY, art.SUNRISE, art.JAMMER, art.BUNKER, art.DUEL, art.PACKAGE,
                      *art.SCENES.values()):
            "".join(block).encode("cp437")
        repr(texts.T).encode("cp437")
        repr(texts.STORY).encode("cp437")
        self.assertEqual(set(texts.T["de"]), set(texts.T["en"]))

    def test_hangup_is_quiet(self):
        self.assertIn("FUNKSTILLE", self.play("de", [" "]))


def link(g):
    with g._tx():
        g.db.execute("INSERT OR IGNORE INTO relay VALUES (13, 1, 'x')")


class Multiplayer(Base):
    def setUp(self):
        super().setUp()
        self.a, self.b = self.game(1), self.game(2)             # zwei Nodes, eine Welt
        self.a.login("1", "Ada")
        self.b.login("2", "Bo")

    def place(self, g, pid, pos, **more):
        self.patch(g, pid, x=pos[0], y=pos[1], power=50, scrap=1000, **more)

    def test_zero_point_is_reachable(self):
        seen, todo = {world.HQ}, [world.HQ]
        while todo:
            here = todo.pop()
            for y in range(world.HEIGHT):
                for x in range(world.WIDTH):
                    if (x, y) not in seen and world.TERRAIN[y][x] != "w" and world.distance(here, (x, y)) <= 2:
                        seen.add((x, y))
                        todo.append((x, y))
        self.assertTrue(any(world.distance(p, world.ZERO) <= world.RANGE for p in seen))

    def test_relays_are_shared(self):
        self.place(self.a, "1", (3, 6))
        self.assertEqual(self.a.build_relay("1"), 1)
        self.place(self.b, "2", (5, 6))                          # nur dank Adas Relais in Reichweite
        self.b.build_relay("2")
        self.assertEqual(self.a.network(), 2)
        self.assertRaises(engine.GameError, self.b.build_relay, "2")
        self.place(self.b, "2", (12, 4))
        self.assertRaisesRegex(engine.GameError, "too_far|jammed|on_water", self.b.build_relay, "2")

    def test_moving_explores_once(self):
        self.a.move("1", 1, 0)
        reach = self.a.player("1")["reach"]
        self.patch(self.a, "1", pending=None, power=20)
        self.a.move("1", -1, 0)
        self.assertEqual(self.a.move("1", 1, 0)[0], "moved")
        self.assertEqual(self.a.player("1")["reach"], reach)

    def test_jammer_shared_loot(self):
        jammer = self.a.jammer()
        spot = (jammer["x"], jammer["y"])
        self.place(self.a, "1", spot)
        self.place(self.b, "2", spot)
        self.a.attack("1")
        self.assertTrue(self.b.attack("2")["combo"])
        for _ in range(40):
            self.patch(self.a, "1", power=50)
            if self.a.attack("1")["destroyed"]:
                break
        self.assertEqual(self.a.jammer()["level"], 2)
        for pid in ("1", "2"):
            self.assertIn("mail_jammer", [m["key"] for m in self.a.read_mail(pid)])
        self.assertGreater(self.a.player("2")["reach"], 0)

    def test_packages(self):
        self.patch(self.a, "1", scrap=500, power=20)
        self.a.send_package("1", "2", 60, "\x1b[31mhallo")
        self.assertEqual(self.b.player("2")["scrap"], 90)
        self.assertNotIn("\x1b", self.b.read_mail("2")[0]["args"]["note"])
        for amount, to in ((50, "2"), (0, "2"), (5, "1"), (5, "99")):
            self.assertRaises(engine.GameError, self.a.send_package, "1", to, amount)

    def test_duel(self):
        duel = self.a.challenge("1", "2")
        self.assertRaises(engine.GameError, self.b.challenge, "2", "1")
        for g, pid, seconds in ((self.a, "1", 30), (self.b, "2", 10)):
            g.start_duel(pid, duel)
            self.clock.now += seconds
            plain = g.db.execute("SELECT plain FROM duel").fetchone()[0]
            self.assertEqual(g.answer_duel(pid, duel, plain.lower()), ("ok", float(seconds)))
        self.assertEqual(self.a.open_duels("1"), [])
        self.assertIn("mail_won", [m["key"] for m in self.a.read_mail("2")])
        self.assertEqual(self.a.player("2")["scrap"], 55)

    def test_duel_expires(self):
        duel = self.a.challenge("1", "2")
        self.a.start_duel("1", duel)
        self.a.answer_duel("1", duel, self.a.db.execute("SELECT plain FROM duel").fetchone()[0])
        self.clock.now += 4 * 86400
        self.assertEqual(self.b.open_duels("2"), [])
        self.assertIn("mail_won", [m["key"] for m in self.a.read_mail("1")])

    def test_presence(self):
        self.a.heartbeat("1")
        self.assertEqual([o["name"] for o in self.b.online()], ["Ada"])
        self.clock.now += 60
        self.assertEqual(self.b.online(), [])


class MultiplayerScreens(Screens):
    def test_every_screen_fits(self):
        g = self.game()
        other = self.game(5)
        other.login("2", "Ein-anderer-langer-Name")
        g.login("1", "Ein-sehr-langer-Name-XY")
        for lang in ("de", "en"):
            other.heartbeat("2")
            g._mail  # Postfach füllen
            with g._tx():
                g._mail("1", "mail_package", who="Ein-anderer-langer-Name", n=100, note="x" * 30)
            jammer = g.jammer()
            self.patch(g, "1", x=jammer["x"], y=jammer["y"], power=20, scrap=900, pending=None, sent=0, duels=0)
            with g._tx():
                g.db.execute("DELETE FROM duel")
                g.db.execute("UPDATE player SET got=0")
            out = self.play(lang, [" ", "k", "x", "q", "p", " ", "f", "1", "d", "f", "1", "p", "20\n", "hi\n", "q",
                                   "t", "1", "\n", "q", "q"])
            self.check(out)
            self.assertIn("VS ", out)
            self.patch(g, "1", x=1, y=6, power=20, pending=None)
            out = self.play(lang, [" ", "k", "d", "d", "b", " ", "a", "\x1b[B", "c", "q", "q"])
            self.check(out)

    test_ascii_and_plain_terminals = test_hangup_is_quiet = None
    test_typing_keeps_spaces_and_umlauts = test_everything_exists_in_cp437 = None


class Installer(Base):
    def instance(self, doors=None):
        base = self.dir / "inst"
        (base / "config").mkdir(parents=True)
        (base / "config" / "bbs.json").write_text("{}", encoding="utf-8")
        if doors is not None:
            (base / "config" / "doors.json").write_text(doors, encoding="utf-8")
        return base

    def doors(self, base):
        return json.loads((base / "config" / "doors.json").read_text(encoding="utf-8"))

    def test_install_update_uninstall(self):
        other = {"key": "G", "name": "Alt", "command": ["x"]}
        base = self.instance(json.dumps([other]))
        _e, backup = install.install(base)
        self.assertEqual(json.loads(backup.read_text(encoding="utf-8")), [other])
        save = base / "doors" / "funkstille" / "data" / "funkstille.db"
        save.write_bytes(b"stand")
        install.install(base, key="z")
        install.install(base)
        doors = self.doors(base)
        self.assertEqual([d["key"] for d in doors], ["G", "Z"])
        self.assertEqual(doors[0], other)
        self.assertEqual(save.read_bytes(), b"stand")
        install.uninstall(base)
        self.assertEqual(self.doors(base), [other])

    def test_refuses_taken_key_and_broken_file(self):
        base = self.instance(json.dumps([{"key": "f", "name": "A", "command": ["x"]}]))
        self.assertRaises(ValueError, install.install, base)
        self.assertFalse((base / "doors").exists())
        (base / "config" / "doors.json").write_text("{kaputt", encoding="utf-8")
        self.assertRaises(ValueError, install.install, base)
        self.assertRaises(ValueError, install.install, self.dir)

    def test_installed_copy_runs(self):
        base = self.instance()
        entry, _b = install.install(base)
        drop = self.dir / "drop"
        drop.mkdir()
        (drop / "DOOR.JSON").write_text(json.dumps({"handle": "Jürgen", "user_id": 5, "lang": "de"},
                                                   ensure_ascii=False), encoding="cp437")
        done = subprocess.run([sys.executable, entry["command"][1], "--dir", str(drop)], input=b" \x20q",
                              capture_output=True, timeout=30)
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        self.assertIn("Jürgen", done.stdout.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
