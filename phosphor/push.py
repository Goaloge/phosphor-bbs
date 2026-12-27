"""Push-Meldungen an das Handy des Sysops über ntfy (https://ntfy.sh oder ein eigener Server).

`ntfy_url` ist die volle Adresse des Themas. Wer den Namen kennt, kann mitlesen, deshalb stehen in den
Meldungen nur Handle, Verbindungsart und Uhrzeit.
"""
from __future__ import annotations

import asyncio
import logging
import time
import urllib.request

log = logging.getLogger("phosphor.push")
_tasks: set = set()

TEXT = {
    "de": {"login": "{handle} hat sich eingeloggt ({via}, {time})", "new_user": "Neuer Benutzer: {handle} ({via}, {time})",
           "page": "{handle} ruft den Sysop ({via}, {time})", "missed": "{handle} wollte den Sysop rufen, niemand erreichbar ({via}, {time})"},
    "en": {"login": "{handle} logged in ({via}, {time})", "new_user": "New user: {handle} ({via}, {time})",
           "page": "{handle} is paging the sysop ({via}, {time})", "missed": "{handle} tried to page the sysop, nobody available ({via}, {time})"},
}
SWITCH = {"login": "push_login", "new_user": "push_new_user", "page": "push_page", "missed": "push_page"}


def _post(url: str, title: str, text: str) -> None:
    request = urllib.request.Request(url, data=text.encode("utf-8"), method="POST",
                                     headers={"Title": title.encode("ascii", "replace").decode("ascii")})
    with urllib.request.urlopen(request, timeout=15) as response:
        response.read(1024)


async def _send(url: str, title: str, text: str) -> None:
    try:
        await asyncio.get_running_loop().run_in_executor(None, _post, url, title, text)
    except Exception as exc:                                   # die Adresse steht bewusst nicht im Protokoll
        log.warning("Push-Meldung nicht gesendet: %s", type(exc).__name__)


def send(cfg, kind: str, user, via: str) -> None:
    """Wartet nicht auf den Server. Sysops (Stufe ab 200) melden sich ohne Push an."""
    url = cfg.ntfy_url.strip()
    if not url.lower().startswith(("https://", "http://")) or not getattr(cfg, SWITCH[kind]):
        return
    if kind in ("login", "new_user") and user.get("level", 0) >= 200:
        return
    text = TEXT["en" if cfg.default_lang == "en" else "de"][kind].format(
        handle=user["handle"], via=via, time=time.strftime("%H:%M"))
    task = asyncio.get_running_loop().create_task(_send(url, cfg.bbs_name, text))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
