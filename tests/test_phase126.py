"""Eigenes Netz: Antrag in der BBS, Aufnahme in der Oberfläche, Infopaket und Nodelist."""
import json
import unittest

import test_phase2
from phosphor import netadmin
from phosphor.ftn import FtnConfig
from phosphor.gui_admin import Data as GuiAdmin
from phosphor.nodelist import Nodelist

NET = {"enabled": True, "address": "99:1/1", "domain": "brainnet", "areas": {"BRAIN_GEN": {"area": "brain", "name": "Allgemein"}},
       "links": [{"name": "Alt", "address": "99:1/4", "password": "x"}]}


class NetAdminTests(unittest.TestCase):
    def test_member_gets_the_next_address_and_appears_in_the_nodelist(self):
        data = json.loads(json.dumps(NET))
        link = netadmin.add_member(data, "", "Keller BBS", "keller.example.org:24600")
        self.assertEqual((link["address"], link["host"], link["port"]), ("99:1/5", "keller.example.org", 24600))
        self.assertTrue(data["hub"])
        self.assertEqual(link["areas"], ["BRAIN_GEN"])
        self.assertEqual(len(link["password"]), 8)
        self.assertNotEqual(link["password"], link["areafix_password"])
        self.assertIn(link["password"], netadmin.infopack(data, "", link, "Chef"))
        text = netadmin.nodelist(data, "", "Chef", {"99:1/5": {"bbs_name": "Keller, BBS", "location": "Berlin", "sysop": "Kai K"}})
        parsed = Nodelist.parse(text.encode("latin-1"))
        self.assertTrue(parsed.crc_ok)
        self.assertEqual(parsed.get(99, 1, 5).name, "Keller BBS")
        self.assertIsNotNone(parsed.get(99, 1, 1))


class NetJoinTests(test_phase2.Phase2Tests):
    async def test_application_and_approval(self):
        base = self.server.base_dir
        (base / "config").mkdir(parents=True, exist_ok=True)
        path = base / "config" / "ftn.json"
        path.write_text(json.dumps(dict(NET, join_open=True, public_host="hub.example.org")), encoding="utf-8")
        user = self.db.get_user_by_handle("bob")["id"]
        self.db.add_application(user, "", "Bobs Box", "Hamburg", "", "")
        app = self.db.applications()[0]
        self.server.config.save(base / "config" / "bbs.json")
        gui = GuiAdmin(base)
        result = gui.write("netadmin_accept", {"id": app["id"]})
        self.assertIn("99:1/5", result["infopack"])
        self.assertEqual(len(FtnConfig.load(path).links), 2)
        self.assertEqual(self.db.applications()[0]["status"], "ok")
        self.assertRaises(ValueError, gui.write, "netadmin_accept", {"id": app["id"]})
        self.assertIn("Bobs_Box", gui.write("netadmin_nodelist", {"network": ""})["text"])

    async def test_caller_applies_with_netjoin(self):
        base = self.server.base_dir
        (base / "config").mkdir(parents=True, exist_ok=True)
        (base / "config" / "ftn.json").write_text(json.dumps(dict(NET, join_open=True)), encoding="utf-8")
        answers = iter(["Kellerbox", "Kiel", "", "hallo"])
        said = []

        class Caller:
            server = self.server
            user = self.db.get_user_by_handle("alice")

            async def say(self, key, **kw):
                said.append(key)

            async def prompt(self, key, maxlen=40, **kw):
                return next(answers)

            async def confirm(self, key, **kw):
                return True

            async def pause(self):
                pass

            class term:
                @staticmethod
                async def send(text):
                    pass

        await netadmin.netjoin(Caller(), "")
        self.assertEqual(said, ["netjoin.intro", "netjoin.sent"])
        self.assertEqual(self.db.applications()[0]["bbs_name"], "Kellerbox")


for _name in dir(test_phase2.Phase2Tests):                      # die geerbten Tests laufen in ihrer eigenen Datei
    if _name.startswith("test_") and _name not in NetJoinTests.__dict__:
        setattr(NetJoinTests, _name, None)

if __name__ == "__main__":
    unittest.main()
