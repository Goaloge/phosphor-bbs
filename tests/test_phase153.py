"""Push-Meldungen über ntfy."""
import asyncio
import unittest
from unittest import mock

from phosphor import push
from phosphor.config import Config


class PushTests(unittest.TestCase):
    def run_send(self, cfg, kind, user):
        async def go():
            push.send(cfg, kind, user, "ssh")
            while push._tasks:
                await asyncio.gather(*list(push._tasks))
        with mock.patch.object(push, "_post") as post:
            asyncio.run(go())
        return post

    def test_push(self):
        cfg = Config()
        anna = {"handle": "Anna", "level": 10, "email": "anna@example.org"}
        self.assertFalse(self.run_send(cfg, "login", anna).called)          # ohne Adresse aus
        cfg.ntfy_url, cfg.default_lang = "https://ntfy.sh/test-thema", "de"
        post = self.run_send(cfg, "login", anna)
        self.assertIn("Anna hat sich eingeloggt (ssh", post.call_args[0][2])
        self.assertNotIn("example.org", post.call_args[0][2])
        self.assertFalse(self.run_send(cfg, "login", {"handle": "Chef", "level": 255}).called)
        cfg.push_login = False
        self.assertFalse(self.run_send(cfg, "login", anna).called)
        self.assertTrue(self.run_send(cfg, "page", anna).called)
        cfg.ntfy_url = "file:///etc/hosts"
        self.assertFalse(self.run_send(cfg, "page", anna).called)


if __name__ == "__main__":
    unittest.main()
