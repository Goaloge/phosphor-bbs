"""Ein weiteres Netz umbenannt (0.55.4): Daten und Ordner im Nachrichtenbaum ziehen mit, nichts geht verloren."""
import asyncio_quiet  # noqa: F401
import json
import tempfile
import unittest
from pathlib import Path

from phosphor.config import Config
from phosphor.server import BBSServer

ME, NET_ME, UPLINK = "2:240/9999", "80:49/8", "80:49/0"


def net(name):
    return {"name": name, "address": NET_ME, "links": [{"name": "Hub", "address": UPLINK, "host": "127.0.0.1", "port": 1, "password": "x"}], "areas": {}}


class RenamedNetTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "config").mkdir()
        self.servers = []

    async def asyncTearDown(self):
        for s in self.servers:
            await s.stop()
            s.db.close()
        self.tmp.cleanup()

    async def boot(self, name):
        cfg = {"enabled": True, "address": ME, "links": [], "areas": {}, "networks": [net(name)]}
        (self.base / "config" / "ftn.json").write_text(json.dumps(cfg))
        s = BBSServer(self.base, Config(host="127.0.0.1", port=0, sysop_name="sysop"))
        await s.start()
        self.servers.append(s)
        return s

    async def test_data_and_folder_follow_the_new_name(self):
        s = await self.boot("fsxnet")
        net_dir = self.base / "data" / "ftn" / "nets"
        self.assertTrue((net_dir / "fsxnet" / ".links").exists())
        (net_dir / "fsxnet" / "subscriptions.json").write_text(json.dumps({"80_49_0": {"add": ["RTN_ADM"], "remove": []}}))
        (net_dir / "fsxnet" / "auto_areas.json").write_text(json.dumps({"areas": {"RTN_ADM": "rtn_adm"}, "files": {}, "day": "", "count": 1}))
        folder = s.db.create_folder("m", None, "fsxnet", "FidoNet")
        s.db.move_area("m", s.db.create_area("rtn_adm", "RTN_ADM"), folder)
        await s.stop()
        s.db.close()
        self.servers.clear()
        s2 = await self.boot("retronet")                                    # der Nutzer benennt das Netz um
        self.assertFalse((net_dir / "fsxnet").exists())
        self.assertEqual(json.loads((net_dir / "retronet" / "subscriptions.json").read_text())["80_49_0"]["add"], ["RTN_ADM"])
        self.assertIn("RTN_ADM", json.loads((net_dir / "retronet" / "auto_areas.json").read_text())["areas"])
        names = [r[0] for r in s2.db.conn.execute("SELECT name FROM folders WHERE kind='m' AND parent_id IS NULL")]
        self.assertEqual(names, ["retronet"])                               # der Ordner heißt jetzt auch so, kein zweiter

    async def test_a_new_net_does_not_take_over_a_foreign_folder(self):
        s = await self.boot("fsxnet")
        net_dir = self.base / "data" / "ftn" / "nets"
        (net_dir / "fsxnet" / ".links").write_text("1_2_3")
        (net_dir / "fsxnet" / "subscriptions.json").write_text(json.dumps({"1_2_3": {"add": ["X"], "remove": []}}))   # anderer Uplink
        await s.stop()
        s.db.close()
        self.servers.clear()
        await self.boot("retronet")
        self.assertTrue((net_dir / "fsxnet" / "subscriptions.json").exists())    # gehörte einem anderen Netz, bleibt liegen


if __name__ == "__main__":
    unittest.main()
