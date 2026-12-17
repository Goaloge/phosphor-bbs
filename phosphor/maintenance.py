"""Wartungsjobs (Sicherung, Aufräumen) und der tägliche Scheduler."""
from __future__ import annotations

import asyncio
import logging
import shutil
import tempfile
import time
from pathlib import Path

from . import backup

from . import qwknet
from .events import Events

log = logging.getLogger("phosphor.maintenance")
DAY = 86400


async def job_backup(server) -> str:
    cfg = server.config
    data = server.base_dir / "data"
    tmp = tempfile.mkdtemp(dir=str(data))
    running = set(getattr(server, "busy_doors", ()))
    try:
        snap = Path(tmp) / "bbs.db"
        server.db.vacuum_into(str(snap))               # konsistenter Schnappschuss (kurz, im Hauptthread)
        loop = asyncio.get_running_loop()
        path = await loop.run_in_executor(
            None, backup.pack, server.base_dir, snap, cfg.backup_files, cfg.backup_keep)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    result = "backup: %s (%.1f MB)" % (path.name, path.stat().st_size / 1048576)
    running |= set(getattr(server, "busy_doors", ()))
    if running:
        note = "door running during backup, save games may be incomplete: %s" % ", ".join(sorted(map(str, running)))
        log.warning(note)
        result += " - " + note
    return result


async def job_cleanup(server) -> str:
    cfg, db, now = server.config, server.db, time.time()
    calls = db.prune_calls(cfg.keep_calls_days) if cfg.keep_calls_days > 0 else 0
    tmp_removed = 0
    for p in server.tmp_dir.iterdir():
        if now - p.stat().st_mtime > DAY:
            shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
            tmp_removed += 1
    ids = db.all_file_ids()
    orphans = 0
    for p in server.files_dir.iterdir():
        if p.is_file() and p.name.isdigit() and int(p.name) not in ids and now - p.stat().st_mtime > DAY:
            p.unlink(missing_ok=True)
            orphans += 1
    missing = server.storage.check()["offline"]
    db.prune_msgids(120)
    db.checkpoint()
    return "cleanup: %d old calls, %d temp items, %d orphaned files removed, %d files offline" % (calls, tmp_removed, orphans, missing)


async def job_purge(server) -> str:
    """Nachrichten nach Aufbewahrungsregeln löschen, inaktive Konten bereinigen, abgelaufene Konten herabstufen."""
    cfg, db = server.config, server.db
    expired = server.apply_expiry()
    deleted = db.purge_all_messages(cfg.msg_max_messages, cfg.msg_max_age_days)
    online = {s.user["id"] for s in server.nodes.values() if s.user}
    purged = []
    for u in db.inactive_users(cfg.purge_inactive_days, cfg.purge_inactive_below_level):
        if u["id"] in online:
            continue
        db.anonymize_user(u["id"])
        purged.append(u["handle"])
        server.audit("inactive account removed: %s (level %d, last login %s)" % (
            u["handle"], u["level"], time.strftime("%Y-%m-%d", time.localtime(u["last_login"] or u["created"]))))
    if deleted or purged:
        db.checkpoint()
    msgs = sum(deleted.values())
    return "purge: %d messages in %d areas, %d inactive accounts, %d accounts expired" % (msgs, len(deleted), len(purged), expired)


async def job_massupload(server) -> str:
    """Neue Dateien aus den Bereichsordnern eintragen (nur solche, die seit zwei Minuten unverändert sind)."""
    from . import filetools
    cfg, db = server.config, server.db
    sysop = next((u for u in db.list_users() if u["level"] >= 200 and u["pw_hash"] != "!"), None)
    if sysop is None:
        return "massupload: no sysop account"
    cands = filetools.scan_areas(server.storage, cfg, min_age=120)
    await asyncio.get_running_loop().run_in_executor(None, filetools.prepare, cfg, cands)
    report = filetools.commit(db, server.storage, cands, filetools.uploader_for(db, cfg, sysop["id"]))
    ok = sum(1 for r in report if r["status"] == "ok")
    changed = len(filetools.apply_index(db, server.storage, cfg, skip=report))
    return "massupload: %d files added, %d skipped, %d descriptions updated" % (ok, len(report) - ok, changed)


JOBS = {"massupload": job_massupload, "backup": job_backup, "cleanup": job_cleanup, "purge": job_purge}


async def run_job(server, name: str) -> str:
    result = await JOBS[name](server)
    log.info(result)
    server.audit("job %s: %s" % (name, result))
    return result


class Scheduler:
    """Startet Jobs einmal täglich zur konfigurierten Uhrzeit (HH:MM, Ortszeit)."""

    def __init__(self, server):
        self.server = server
        self.last_run = {}
        self.events = None                             # entsteht erst, wenn der Planer wirklich läuft

    def due(self, now_hm: str, today: str):
        cfg = self.server.config
        times = {"backup": cfg.backup_time, "cleanup": cfg.cleanup_time, "purge": cfg.purge_time, "massupload": cfg.massupload_time}
        return [name for name, at in times.items()
                if at and at == now_hm and self.last_run.get(name) != today]

    async def poll_qwk(self, now: float) -> None:
        for hub in getattr(self.server, "qwk_hubs", []):
            every = hub["poll_minutes"] * 60
            if every and now - self.last_run.get("qwk:" + hub["id"], 0) >= every:
                self.last_run["qwk:" + hub["id"]] = now
                try:
                    log.info(await qwknet.poll(self.server, hub))
                except Exception:
                    log.exception("QWK-Netz %s", hub["name"])

    async def run(self) -> None:
        self.events = Events(self.server.base_dir, self.server.audit)
        try:
            await self._loop()
        finally:
            self.events.stop()

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(20)
            await self.poll_qwk(time.time())
            try:
                self.events.tick(time.time())
            except Exception:
                log.exception("Ereignisse")
            for name in self.due(time.strftime("%H:%M"), time.strftime("%Y-%m-%d")):
                self.last_run[name] = time.strftime("%Y-%m-%d")
                try:
                    await run_job(self.server, name)
                except Exception:
                    log.exception("Job %s fehlgeschlagen", name)
