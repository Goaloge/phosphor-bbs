"""Enter an Socket-Doors: hinter jedem CR ein zweites Zeichen, sonst bleibt es in OpenDoors-Programmen liegen."""
import unittest

from phosphor.doors import socket_keys


class SocketKeys(unittest.TestCase):
    def test_bare_cr_gets_nul(self):
        self.assertEqual(socket_keys(b"/scroll\r"), b"/scroll\r\x00")
        self.assertEqual(socket_keys(b"a\r\rb"), b"a\r\x00\r\x00b")

    def test_pairs_and_other_keys_stay(self):
        for data in (b"\r\n", b"\r\x00", b"\x1b[A\x1b[V", b"abc"):
            self.assertEqual(socket_keys(data), data)


if __name__ == "__main__":
    unittest.main()
