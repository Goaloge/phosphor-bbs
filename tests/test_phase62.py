"""Netmail-Flags Crash, Hold, Direct."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phosphor import ftn
from test_phase8 import A, ME, HubBase


class FlagTests(HubBase):
    def queue(self, dest, flag, subject):
        uid = self.server.db.get_user_by_handle("alice")
        uid = uid["id"] if uid else self.server.db.create_user("alice", "x")
        self.server.db.add_netmail_out(uid, "Bob", dest, subject, "text", flag)

    def read(self, link, held):
        out = []
        for p in self.mgr.outbound_files(link, held):
            out += ftn.read_packet(p.read_bytes())[3]
        return {m.subject: m.attr for m in out}

    async def test_attributes_and_hold(self):
        link = self.mgr.link_for(ftn.Addr.parse(A))
        self.queue(A, "", "normal")
        self.queue(A, "crash", "eilig")
        self.queue(A, "hold", "liegt")
        self.mgr.scan()
        self.assertEqual(self.read(link, False), {"normal": 1, "eilig": 1 | ftn.ATTR_CRASH})
        self.assertEqual(self.read(link, True)["liegt"], 1 | ftn.ATTR_HOLD)

    async def test_direct_needs_own_link(self):
        self.assertIsNotNone(self.mgr.direct_link(ftn.Addr.parse(A)))
        self.assertIsNone(self.mgr.direct_link(ftn.Addr.parse("2:250/7")))
        self.queue("2:250/7", "direct", "kein Weg")
        self.mgr.scan()
        self.assertEqual(len(self.server.db.pending_netmail()), 1)     # nicht heimlich anders geleitet


if __name__ == "__main__":
    unittest.main()
