"""DOS-Doors: DOSBox-X wird durch ein kleines Programm ersetzt, das sich wie dessen virtuelles Modem verbindet."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import asyncio
import json
import os
import re
import sys
import unittest

from phosphor.doors import door_problem
from test_phase5a import Base, ENTER

FAKE = """#!%s
import re, socket, sys, os
conf = open(sys.argv[sys.argv.index("-conf") + 1], encoding="utf-8").read()
port = int(re.search(r"port:(\\d+)", conf).group(1))
game = re.search(r'mount c "(.*)"', conf).group(1)
info = open(os.path.join(game, "NODE1", "DORINFO1.DEF"), "rb").read().decode("cp437").split("\\r\\n")
s = socket.create_connection(("127.0.0.1", port))
s.sendall(("DOS-SPIEL %%s START=%%s\\r\\n" %% (info[6], "run.bat 1" in conf)).encode("cp437") + b"\\xdb\\r\\n")
got = b""
while not got.endswith(b"\\r"):
    got += s.recv(100)
s.sendall(b"DU SAGTEST " + got + b"\\n")
"""


class ProblemTests(unittest.TestCase):
    def test_required_fields(self):
        self.assertEqual(door_problem({"type": "dos", "dos_dir": "x", "dos_command": "y"}), "")
        self.assertIn("dos_dir", door_problem({"type": "dos", "dos_command": "y"}))
        self.assertIn("command", door_problem({}))


@unittest.skipIf(os.name == "nt", "braucht ein ausführbares Skript")
class DosDoorTests(Base):
    def prepare(self):
        self.game = self.base / "spiel"
        self.game.mkdir(parents=True)
        fake = self.base / "fake-dosbox"
        fake.write_text(FAKE % sys.executable)
        fake.chmod(0o755)
        (self.base / "config").mkdir(parents=True, exist_ok=True)
        (self.base / "config" / "doors.json").write_text(json.dumps([
            {"key": "D", "name": "Dosspiel", "type": "dos", "dos_dir": str(self.game), "dos_command": "run.bat {node}",
             "dosbox": str(fake), "single": True}]))

    async def test_output_and_input_go_through_the_virtual_modem(self):
        c = await self.telnet_login("alice")
        c.send("G")
        await c.expect("Doors / Games ===")
        c.send("D")
        await c.expect("DOS-SPIEL alice START=True")
        c.send("hallo" + ENTER)
        await c.expect("DU SAGTEST hallo")
        for _ in range(100):                                 # nach dem Spiel werden die Dropfiles entfernt
            if not (self.game / "NODE1").exists():
                break
            await asyncio.sleep(0.05)
        self.assertFalse((self.game / "NODE1").exists())

    async def test_second_caller_has_to_wait(self):
        self.server.__dict__["busy_doors"] = {"D"}
        c = await self.telnet_login("alice")
        c.send("G")
        await c.expect("Doors / Games ===")
        c.send("D")
        await c.expect("in use")


if __name__ == "__main__":
    unittest.main()
