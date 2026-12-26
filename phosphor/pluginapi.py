"""Die zugesicherte Schnittstelle „API 1“: `Call` (ein Anruf) und `api.bbs` (Daten der BBS).

Was hier nicht steht, ist nicht zugesichert.
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Dict, List, Optional

from . import listview
from .terminal import clean_text, esc
from .theme import SCREEN_NAME, read_art

MAX_TIME_GIFT = 120                                   # Minuten je Gutschrift


def public_user(u: Optional[Dict[str, Any]]) -> Optional[SimpleNamespace]:
    """Ohne Passwort-Hash, E-Mail, Geburtsdatum und Adresse."""
    if not u:
        return None
    return SimpleNamespace(id=u["id"], handle=u["handle"], level=u["level"], lang=u.get("lang", ""), location=u.get("location", ""))


class Call:
    """Ein Anruf, so wie ihn ein Plugin sieht."""

    def __init__(self, session, api):
        self._s, self._api = session, api

    @property
    def user(self):
        user = public_user(self._s.user)
        if user:
            user.lang = self._s.lang
        return user

    node = property(lambda self: self._s.node)
    width = property(lambda self: self._s.term.width)
    height = property(lambda self: self._s.term.height)
    ansi = property(lambda self: bool(self._s.term.ansi))

    async def say(self, key: str, **values: Any) -> None:
        await self._s.say(key, **{k: esc(str(v)) for k, v in values.items()})

    async def write(self, text: str) -> None:
        await self._s.term.send(text, self._s.ctx())

    async def screen(self, name: str) -> bool:
        if SCREEN_NAME.match(name) and self._api.path:
            own = self._s.theme.screen("%s-%s" % (self._api.name, name), self._s.lang, self.width)    # im Editor geändert
            if own is not None:
                await self._s.term.send(own + "|07", self._s.ctx())
                return True
            back = self._s.theme.fallback(self._s.lang)
            for fn in ("%s.%s.ans" % (name, self._s.lang), name + ".ans", "%s.%s.ans" % (name, back)):
                path = self._api.path / "screens" / fn
                if path.is_file():
                    await self._s.term.send(read_art(path.read_bytes()) + "|07", self._s.ctx())
                    return True
        return await self._s.show(name)

    async def ask(self, key: str, maxlen: int = 40, secret: bool = False, **values: Any) -> str:
        return (await self._s.prompt(key, maxlen, secret, **{k: esc(str(v)) for k, v in values.items()})).strip()

    async def key(self) -> str:
        return await self._s.term.read_key()

    async def confirm(self, key: str, default: bool = True, **values: Any) -> bool:
        return await self._s.confirm(key, default, **{k: esc(str(v)) for k, v in values.items()})

    async def choose(self, rows: List[str], title: str = "") -> Optional[int]:
        """Liste mit Auswahlbalken; liefert die Nummer (ab 0) oder None."""
        rows = [str(r) for r in rows]
        if not rows:
            return None
        head = "|CL|11%s|07\n" % esc(title) if title else "\n"
        if not listview.enabled(self._s):
            await self.write(head + "".join("|14%3d |07%s|07\n" % (i + 1, r) for i, r in enumerate(rows)) + "|15# |07")
            raw = (await self._s.term.read_line(6)).strip()
            return int(raw) - 1 if raw.isdigit() and 0 < int(raw) <= len(rows) else None
        event, index = await listview.pick(self._s, len(rows), lambda i: [rows[i]], header=head)
        await self.write("|16|07\n")
        return index if event == "enter" else None

    async def pause(self) -> None:
        await self._s.pause()

    def add_time(self, minutes: int) -> None:
        """Dem Anrufer heute Zeit gutschreiben (höchstens 120 Minuten je Aufruf)."""
        self._s.shift_time(-60 * max(0, min(int(minutes), MAX_TIME_GIFT)))

    @staticmethod
    def clean(text: Any) -> str:
        """Fremden Text von Steuerzeichen und Farbcodes befreien."""
        return "\n".join(esc(clean_text(line)) for line in str(text).replace("\r", "").split("\n"))


def _line(text: Any, limit: int) -> str:
    return clean_text(str(text)).replace("\n", " ").strip()[:limit]


def _body(text: Any) -> str:
    return "\n".join(clean_text(l) for l in str(text).replace("\r", "").split("\n"))[:16000]


class Bbs:
    """`api.bbs`: Benutzer, Nachrichten und Dateien, mit den Zugriffsregeln der BBS."""

    def __init__(self, api):
        self.users = SimpleNamespace(get=self._user, find=self._find, online=self._online)
        self.areas = SimpleNamespace(list=self._areas, post=self._post)
        self.mail = SimpleNamespace(send=self._mail)
        self.oneliners = SimpleNamespace(add=self._oneliner)
        self.files = SimpleNamespace(areas=self._file_areas, list=self._files)
        self._api = api

    @property
    def _db(self):
        return self._api.server.db

    def _row(self, user: Any) -> Dict[str, Any]:
        row = self._db.get_user(getattr(user, "id", user))
        if not row or row.get("locked"):
            raise ValueError("unknown user")
        return row

    def _user(self, user_id: int):
        return public_user(self._db.get_user(user_id))

    def _find(self, handle: str):
        return public_user(self._db.get_user_by_handle(str(handle)))

    def _online(self) -> List[Any]:
        return [public_user(s.user) for s in self._api.server.nodes.values() if s.user]

    def _areas(self, user: Any) -> List[Dict[str, Any]]:
        u = self._row(user)
        return [{"id": a["id"], "tag": a["tag"], "name": a["name"], "network": bool(a.get("echotag"))}
                for a in self._db.areas(u["level"], u["id"])]

    def _post(self, area: Any, user: Any, subject: str, text: str) -> int:
        u, db = self._row(user), self._db
        found = next((a for a in db.areas(u["level"], u["id"]) if area in (a["id"], a["tag"])), None)
        if found is None or u["level"] < found["write_level"] or not db.acs_ok(found.get("post_acs", ""), u["id"], u["level"]):
            raise PermissionError("this user may not write in that area")
        if found.get("echotag") and not self._api.network_allowed:
            raise PermissionError("the sysop has not allowed this plugin to post in networks")
        subject = _line(subject, 60)
        if not subject or not str(text).strip():
            raise ValueError("subject and text required")
        return db.post_message(found["id"], u["id"], subject, _body(text))

    def _mail(self, from_user: Any, to_user: Any, subject: str, text: str) -> int:
        sender, target = self._row(from_user), self._row(to_user)
        return self._db.send_mail(sender["id"], target["id"], _line(subject, 60) or "(no subject)", _body(text))

    def _oneliner(self, user: Any, text: str) -> None:
        line = _line(text, 70)
        if line:
            self._db.add_oneliner(self._row(user)["id"], line)

    def _file_areas(self, user: Any) -> List[Dict[str, Any]]:
        u = self._row(user)
        return [{"id": a["id"], "tag": a["tag"], "name": a["name"]} for a in self._db.file_areas(u["level"], u["id"])]

    def _files(self, area: Any, user: Any) -> List[Dict[str, Any]]:
        found = next((a for a in self._file_areas(user) if area in (a["id"], a["tag"])), None)
        if found is None:
            raise PermissionError("this user may not see that area")
        return [{k: f.get(k) for k in ("id", "name", "description", "size", "downloads")}
                for f in self._db.list_files(found["id"]) if f.get("status", "ok") == "ok"]
