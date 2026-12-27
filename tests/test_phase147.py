"""Echter Name und Geburtsdatum stehen nach dem ersten Eintragen fest."""
import asyncio
import unittest
from types import SimpleNamespace

from phosphor import actions


class Stub:
    def __init__(self, row, answers):
        self.row, self.answers, self.asked, self.user = dict(row), list(answers), [], dict(row, id=1)
        db = SimpleNamespace(get_user=lambda uid: self.row, update_user=lambda uid, **kw: self.row.update(kw))
        cfg = SimpleNamespace(reg_fields=["real_name", "birthdate"], reg_required=[], min_age=0, email_verify=False)
        self.server = SimpleNamespace(db=db, config=cfg)
        self.apply_prefs = lambda: None
        self.term = SimpleNamespace(send=self._none, ansi=False, height=25)

    async def _none(self, *a, **kw):
        pass

    say = pause = _none

    def t(self, key, **kw):
        return key

    async def _ask_name(self, required):
        self.asked.append("name")
        return self.answers.pop(0)

    async def prompt(self, key, width):
        self.asked.append(key)
        return self.answers.pop(0)


class ProfileLockTest(unittest.TestCase):
    def test_entered_values_are_fixed(self):
        s = Stub({"real_name": "Erika Muster", "birthdate": "1980-05-01"}, ["1", "2", ""])
        asyncio.run(actions.edit_profile(s, ""))
        self.assertEqual(s.asked, ["pick.number"] * 3)               # beide Felder gewählt, nichts neu gefragt
        self.assertEqual(s.row["real_name"], "Erika Muster")

    def test_empty_values_can_be_entered(self):
        s = Stub({"real_name": "", "birthdate": ""}, ["1", "Erika Muster", "2", "1980-05-01", ""])
        asyncio.run(actions.edit_profile(s, ""))
        self.assertEqual((s.row["real_name"], s.row["birthdate"]), ("Erika Muster", "1980-05-01"))


class LanguageSwitchTest(unittest.TestCase):
    def test_text_may_use_lang_placeholder(self):
        """„Sprache wechseln“ brach den Anruf ab: der Platzhalter {lang} stieß mit dem Parameter zusammen."""
        from phosphor.session import Session
        sent = []

        async def send(text, ctx=None):
            sent.append(text)
        theme = SimpleNamespace(t=lambda lang, key, /, **kw: "%s:%s" % (lang, kw["lang"]))
        s = SimpleNamespace(term=SimpleNamespace(send=send), lang="en", ctx=dict, theme=theme)
        s.t = Session.t.__get__(s)
        asyncio.run(Session.say(s, "profile.lang.set", lang="de"))
        self.assertEqual(sent, ["en:de|07\n"])

    def test_theme_accepts_lang_placeholder(self):
        from phosphor.theme import Theme
        stub = SimpleNamespace(languages=["de"])
        self.assertRaises(AttributeError, Theme.t, stub, "de", "profile.lang.set", lang="de")   # kein TypeError mehr


if __name__ == "__main__":
    unittest.main()
