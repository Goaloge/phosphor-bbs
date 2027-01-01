"""Werbetext verteilen: in einem einstellbaren Abstand den eigenen Text der BBS in ausgewählte Bretter schreiben.

Netzbretter verschicken die Nachricht wie jede andere lokale Nachricht beim nächsten Abruf. `{bbs}` und `{sysop}` im Betreff und
Text werden durch den Namen der BBS und des Sysops ersetzt.

Bretter aus `ad_art_boards` bekommen dazu das ANSI-Bild `ad_art`; alle anderen nur den Text.
"""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import List, Optional

from . import gallery, msgart
from .theme import read_art

log = logging.getLogger("phosphor.advert")


def _state_file(server):
    return server.base_dir / "data" / "advert.json"


def _last(server) -> int:
    try:
        return int(json.loads(_state_file(server).read_text(encoding="utf-8"))["last"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def _save(server, now: int) -> None:
    path = _state_file(server)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"last": now}), encoding="utf-8")
    os.replace(tmp, path)


def _fill(cfg, text: str) -> str:
    return text.replace("{bbs}", cfg.bbs_name).replace("{sysop}", cfg.sysop_name)


BUILTIN = Path(__file__).parent / "themes" / "default" / "screens" / "advert.ans"


def pictures(base) -> List[str]:
    """Wählbare Werbebilder: das mitgelieferte und alles aus der Gemäldesammlung."""
    own = [p["path"].name for p in gallery.pictures(Path(base) / "gallery")]
    return own + ([] if BUILTIN.name in own else [BUILTIN.name])


def _art(server) -> str:
    """Das eingestellte Bild als ANSI-Zeilen, "" wenn keines eingestellt oder nicht brauchbar ist."""
    name = Path(server.config.ad_art.strip()).name          # nur Dateinamen, keine Pfade
    if not name:
        return ""
    path = Path(server.base_dir) / "gallery" / name
    if not path.is_file() and name == BUILTIN.name:
        path = BUILTIN
    try:
        art = msgart.to_ansi(_fill(server.config, read_art(path.read_bytes())))
    except (OSError, UnicodeError):
        art = ""
    if not art or art.count("\n") >= msgart.MAX_ROWS or len(art) > msgart.MAX_CHARS:
        log.warning("Werbetext: Bild %r fehlt oder ist zu groß", name)
        return ""
    return art


def post(server, now: Optional[int] = None) -> str:
    """Den Werbetext jetzt schreiben. Gibt eine Zeile für das Protokoll zurück."""
    cfg, db = server.config, server.db
    now = int(now or time.time())
    text = _fill(cfg, cfg.ad_text).rstrip()
    art = _art(server) if cfg.ad_art_boards else ""
    plain = msgart.insert(text, "")
    pictured = plain if not art else msgart.insert(text, art) if msgart.wanted(text) else (art + "\n\n" + plain).rstrip()
    if not plain.strip() and not art:
        return "advert: no text"
    areas = {}
    for names, body in ((cfg.ad_boards, plain), (cfg.ad_art_boards, pictured)):     # steht ein Brett in beiden, gewinnt das Bild
        for name in names:
            area = db.area_by_tag(name.strip().lower()) or db.area_by_echotag(name.strip())
            if area is None:
                log.warning("Werbetext: Brett %r gibt es nicht", name)
            elif body.strip():
                areas[area["id"]] = (area, body)
    if not areas:
        return "advert: no board"
    sysop = db.get_user_by_handle(cfg.sysop_name)
    if sysop is None:
        return "advert: no sysop account"
    subject = (_fill(cfg, cfg.ad_subject).strip() or cfg.bbs_name)[:60]
    done = 0
    for area, body in areas.values():
        try:
            db.post_message(area["id"], sysop["id"], subject, body, to_name="All")
            done += 1
        except ValueError as exc:                 # etwa ein Netz mit Echtnamenpflicht ohne echten Namen beim Sysop
            log.warning("Werbetext in %s nicht möglich: %s", area["tag"], exc)
    if done:
        _save(server, now)
    return "advert: posted in %d boards" % done


def tick(server, now: Optional[float] = None) -> Optional[str]:
    """Vom Planer regelmäßig aufgerufen: fällig, wenn seit dem letzten Versand `ad_days` Tage vergangen sind."""
    cfg = server.config
    if cfg.ad_days <= 0 or not (cfg.ad_boards or cfg.ad_art_boards) or not (cfg.ad_text.strip() or cfg.ad_art):
        return None
    now = int(now or time.time())
    last = _last(server)
    if last and now - last < cfg.ad_days * 86400:
        return None
    result = post(server, now)
    log.info(result)
    server.audit(result)
    return result
