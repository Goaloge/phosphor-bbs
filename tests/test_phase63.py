"""Eigene Fragen bei der Registrierung und CHAIN.TXT."""
import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import doors
from phosphor.config import Config
from phosphor.server import BBSServer
from test_phosphor import Client


class SignupTests(unittest.IsolatedAsyncioTestCase):
    async def test_questions_are_asked_stored_and_mailed(self):
        with tempfile.TemporaryDirectory() as d:
            server = BBSServer(Path(d), Config(host="127.0.0.1", port=0, detect_terminal=False,
                                               reg_question1="*Woher kennst du uns?", reg_question3="Lieblingsspiel"))
            server.db.create_user("sysop", "x", level=255)
            await server.start()
            r, w = await asyncio.open_connection("127.0.0.1", server.port)
            c = Client(r, w)
            try:
                for wait, key in (("Language", "E"), ("Choose", "3"), ("Handle", "NEW\r"), ("Choose a handle", "tester\r"),
                                  ("Choose a password", "secret123\r"), ("Repeat password", "secret123\r")):
                    await c.expect(wait)
                    c.send(key)
                for answer in ("x y", "x@example.org", "x"):
                    await c.expect("(optional): ")
                    c.send(answer + "\r")
                await c.expect("Woher kennst du uns?: ")
                c.send("\r")                                          # Pflicht: wird erneut gefragt
                await c.expect("Woher kennst du uns?: ")
                c.send("Aus dem |12Netz\r")
                await c.expect("Lieblingsspiel: ")
                c.send("\r")
                await c.expect("Account created")
                user = server.db.get_user_by_handle("tester")
                self.assertEqual(user["answers"], "Woher kennst du uns?\tAus dem /12Netz\nLieblingsspiel\t")
                bodies = [dict(m)["body"] for m in server.db.conn.execute("SELECT * FROM mail")]
                self.assertTrue(any("Woher kennst du uns?: Aus dem" in b for b in bodies))
                server.db.anonymize_user(user["id"])
                self.assertEqual(server.db.get_user(user["id"])["answers"], "")
            finally:
                w.close()
                await server.stop()


class ChainTests(unittest.TestCase):
    def test_chain_txt(self):
        user = {"id": 7, "handle": "alice", "real_name": "Alice A", "birthdate": "2000-01-01", "gender": "f",
                "level": 10, "last_login": 0}
        sess = SimpleNamespace(server=SimpleNamespace(config=Config()), user=user, node=2,
                               term=SimpleNamespace(width=80, height=25, ansi=True))
        lines = doors.chain_txt(sess, "C:\\NODE2\\", 30)
        self.assertEqual(len(lines), 32)
        self.assertEqual((lines[1], lines[10], lines[12], lines[13], lines[15], lines[16]),
                         ("alice", "10", "0", "1", "1800.00", "C:\\NODE2\\"))


if __name__ == "__main__":
    unittest.main()
