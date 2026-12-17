"""AreaFix: %ALL, %-ALL und %RESCAN."""
import asyncio_quiet  # noqa: F401  (siehe asyncio_quiet.py)
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from phosphor import ftn
from test_phase8 import A, ME, HubBase, echo_msg, net_msg


class AreaFixBulkTests(HubBase):
    async def ask(self, *lines):
        self.clear_out()
        await self.deliver(A, [net_msg(A, ME, to="AreaFix", subject="afA", text="\n".join(lines))])
        self.mgr.scan()
        link = self.mgr.link_for(ftn.Addr.parse(A))
        return self.out(A), set(link.areas)

    async def test_all_rescan_and_none(self):
        await self.deliver(A, [echo_msg(A, subject="alt1"), echo_msg(A, subject="alt2"), echo_msg(A, subject="alt3")])
        msgs, areas = await self.ask("%ALL")
        self.assertEqual(areas, {"TEST_ECHO", "NEW_ECHO"})
        msgs, _ = await self.ask("%RESCAN TEST_ECHO 2", "%RESCAN SECRET")
        self.assertEqual([m.subject for m in msgs if m.subject.startswith("alt")], ["alt2", "alt3"])
        echo = [m for m in msgs if m.subject == "alt3"][0]
        self.assertEqual(echo.area, "TEST_ECHO")
        report = "\n".join([m for m in msgs if m.frm == "AreaFix"][0].body)
        self.assertIn("2 messages rescanned", report)
        self.assertIn("not subscribed", report)
        _, areas = await self.ask("%-ALL")
        self.assertEqual(areas, set())


if __name__ == "__main__":
    unittest.main()
