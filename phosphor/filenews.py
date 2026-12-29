"""Neue Dateien melden: in einem einstellbaren Abstand eine Nachricht mit den neuesten Dateien in ausgewählte Bretter schreiben.

Netzbretter verschicken die Nachricht wie jede andere lokale Nachricht beim nächsten Abruf. Genannt werden nur Dateien, die ein
neuer Benutzer sehen darf (Stufe, Gruppen, ACS), damit nichts aus geschützten Bereichen ins Netz gelangt.
"""
from __future__ import annotations

import json
import logging
import os
import textwrap
import time
from typing import Any, Dict, List, Optional

from . import colordesc

log = logging.getLogger("phosphor.filenews")

MAX_FILES = 100                                   # so viele höchstens in einer Nachricht, die neuesten zuerst
TEXTS = {
    "de": {"subject": "Neue Dateien bei %s", "intro": "Neu seit dem %s:", "area": "Bereich: %s",
           "more": "... und %d weitere Dateien.", "outro": "Abholen kannst du sie bei %s."},
    "en": {"subject": "New files at %s", "intro": "New since %s:", "area": "Area: %s",
           "more": "... and %d more files.", "outro": "Get them at %s."},
}


def _state_file(server):
    return server.base_dir / "data" / "filenews.json"


def _load(server) -> Dict[str, int]:
    try:
        return json.loads(_state_file(server).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(server, since: int) -> None:
    path = _state_file(server)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"since": since}), encoding="utf-8")
    os.replace(tmp, path)


def new_public_files(db, level: int, since: int, wanted: List[str]) -> List[Dict[str, Any]]:
    """Freigegebene Dateien ab `since`, die die Stufe `level` sehen darf; `wanted` grenzt auf Bereichs-Kürzel ein."""
    rows = db.public_files_since(since, level)
    tags = {t.strip().lower() for t in wanted if t.strip()}
    return [f for f in rows if not tags or str(f["area_tag"]).lower() in tags]


def compose(cfg, files: List[Dict[str, Any]], since: int) -> str:
    text = TEXTS.get(cfg.filenews_lang, TEXTS["en"])
    shown = files[:MAX_FILES]
    lines = [text["intro"] % time.strftime("%d.%m.%Y", time.localtime(since)), ""]
    for area in sorted({f["area_name"] for f in shown}, key=str.lower):
        lines.append(text["area"] % area)
        for f in shown:
            if f["area_name"] != area:
                continue
            size = f["size"]
            human = "%d B" % size if size < 1024 else "%d KB" % (size // 1024) if size < 1024 * 1024 else "%.1f MB" % (size / 1048576.0)
            lines.append("  %s  (%s)" % (f["name"], human))
            about = " ".join(colordesc.strip(str(f["description"] or "")).split())
            lines += textwrap.wrap(about, 70, initial_indent="    ", subsequent_indent="    ")[:3]
        lines.append("")
    if len(files) > len(shown):
        lines += [text["more"] % (len(files) - len(shown)), ""]
    lines.append(text["outro"] % cfg.bbs_name)
    return "\n".join(lines)


def post(server, now: Optional[int] = None) -> str:
    """Die Meldung jetzt schreiben. Gibt eine Zeile für das Protokoll zurück."""
    cfg, db = server.config, server.db
    now = int(now or time.time())
    since = _load(server).get("since") or now - max(1, cfg.filenews_days or 7) * 86400
    areas = []
    for name in cfg.filenews_boards:
        area = db.area_by_tag(name.strip().lower()) or db.area_by_echotag(name.strip())
        if area is None:
            log.warning("Dateimeldung: Brett %r gibt es nicht", name)
        else:
            areas.append(area)
    if not areas:
        return "filenews: no board"
    files = new_public_files(db, cfg.new_user_level, since, cfg.filenews_areas)
    if not files:
        _save(server, now)
        return "filenews: nothing new"
    sysop = db.get_user_by_handle(cfg.sysop_name)
    if sysop is None:
        return "filenews: no sysop account"
    subject = (TEXTS.get(cfg.filenews_lang, TEXTS["en"])["subject"] % cfg.bbs_name)[:60]
    body = compose(cfg, files, since)
    done = 0
    for area in areas:
        try:
            db.post_message(area["id"], sysop["id"], subject, body, to_name="All")
            done += 1
        except ValueError as exc:                 # etwa ein Netz mit Echtnamenpflicht ohne echten Namen beim Sysop
            log.warning("Dateimeldung in %s nicht möglich: %s", area["tag"], exc)
    if done:
        _save(server, now)
    return "filenews: %d files announced in %d boards" % (len(files), done)


def tick(server, now: Optional[float] = None) -> Optional[str]:
    """Vom Planer regelmäßig aufgerufen: fällig, wenn seit der letzten Meldung `filenews_days` Tage vergangen sind."""
    cfg = server.config
    if cfg.filenews_days <= 0 or not cfg.filenews_boards:
        return None
    now = int(now or time.time())
    last = _load(server).get("since")
    if last and now - last < cfg.filenews_days * 86400:
        return None
    result = post(server, now)
    log.info(result)
    server.audit(result)
    return result
