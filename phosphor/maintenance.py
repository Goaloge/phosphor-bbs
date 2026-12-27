"""Wartungsjobs (Sicherung, Aufräumen) und der tägliche Scheduler."""
from __future__ import annotations

import asyncio
import logging
import shutil
import tempfile
import time
from pathlib import Path

from . import backup
from . import advert, filenews, report

from . import qwknet
from .terminal import esc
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
        areas = [(a["tag"], server.storage.area_dir(a)) for a in server.db.all_areas("f")]
        status = await loop.run_in_executor(          # zweites Ziel und Befehl dürfen dauern: nicht im Hauptthread
            None, backup.finish, server.base_dir, path, cfg, backup.mirror_sources(server.base_dir, areas))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    result = "backup: %s (%.1f MB)" % (path.name, path.stat().st_size / 1048576)
    for problem in backup.problems(status):
        log.warning("Sicherung: %s", problem)
        result += " - " + problem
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


async def job_filenews(server) -> str:
    """Die Meldung über neue Dateien sofort schreiben."""
    return filenews.post(server)


async def job_advert(server) -> str:
    return advert.post(server)


JOBS = {"advert": job_advert, "filenews": job_filenews, "massupload": job_massupload, "backup": job_backup, "cleanup": job_cleanup, "purge": job_purge}


async def run_job(server, name: str) -> str:
    result = await JOBS[name](server)
    log.info(result)
    server.audit("job %s: %s" % (name, result))
    return result


def notice(server, text: str) -> str:
    """Durchsage an alle Anrufer; erscheint beim nächsten Menü."""
    sessions = [s for s in server.nodes.values() if s.user]
    for s in sessions:
        if len(s.notices) < 20:
            s.notices.append(esc(text))
    return "%d Anrufer benachrichtigt" % len(sessions)


async def logoff(server, warn: int) -> str:
    """Alle Anrufer außer Sysops warnen (sofort auf den Bildschirm) und nach `warn` Minuten trennen."""
    texts = {"de": "Die BBS meldet dich in %d Minute(n) ab.", "en": "The BBS will log you off in %d minute(s)."}
    for s in list(server.nodes.values()):
        if s.level < 200 and warn and not getattr(s.stream, "transfer", False):
            try:
                await asyncio.wait_for(s.term.send("\r\n|14*** |15" + texts.get(getattr(s, "lang", "de"), texts["en"]) % warn + "|14 ***|07\r\n"), 2)
            except Exception:                                    # noqa: BLE001 - Verbindung kann weg sein
                pass
    await asyncio.sleep(warn * 60)
    gone = [s for s in server.nodes.values() if s.level < 200]
    for s in gone:
        await server._disconnect(s, "login.kicked")
    return "%d Anrufer abgemeldet" % len(gone)


def post_textfile(server, area: str, file: str, subject: str) -> str:
    """Eine Textdatei aus textfiles/ als Nachricht in ein Brett (Name oder Echotag) schreiben, als Sysop."""
    db, want = server.db, area.strip().lower()
    boards = db.all_areas("m")
    found = next((a for a in boards if str(a.get("echotag") or "").lower() == want), None) or next(
        (a for a in boards if a["name"].lower() == want), None)
    if found is None:
        raise ValueError("Brett „%s“ gibt es nicht" % area)
    path = server.base_dir / "textfiles" / file
    raw = path.read_bytes()[:32000]
    try:
        body = raw.decode("utf-8")
    except UnicodeDecodeError:
        body = raw.decode("cp437", "replace")
    body = "".join(c for c in body.replace("\r\n", "\n") if c.isprintable() or c == "\n").strip()
    if not body:
        raise ValueError("Die Datei %s ist leer" % file)
    sysop = next((u for u in db.list_users() if u["level"] >= 200 and u["pw_hash"] != "!"), None)
    if sysop is None:
        raise ValueError("kein Sysop-Konto")
    db.post_message(found["id"], sysop["id"], subject.strip()[:60], body)
    return "%s in „%s“ gepostet" % (file, found["name"])


async def run_action(server, event) -> str:
    """Eingebaute Aktion eines Ereignisses (events.json, `action`)."""
    action = event["action"]
    if action == "notice":
        return notice(server, str(event["text"]).strip()[:200])
    if action == "post":
        return post_textfile(server, str(event["area"]), str(event["file"]), str(event["subject"]))
    if action == "logoff":
        return await logoff(server, event.get("warn", 5))
    if action in ("areafix", "filefix"):
        from .gui_admin import Data
        robot = "AreaFix" if action == "areafix" else "FileFix"
        return Data(server.base_dir).areafix(address=str(event["address"]).strip(), query="list", robot=robot)["message"]
    if action != "poll":
        return await run_job(server, action)
    mgr, want = getattr(server, "ftn", None), str(event.get("address", "")).strip()
    links = [l for l in mgr.all_links() if not want or str(l.address) == want] if mgr else []
    links = [l for l in links if mgr.endpoint(l) is not None or want]
    if not links:
        raise ValueError("keine Gegenstelle zum Anrufen" + (": %s" % want if want else ""))
    done, failed = [], False
    for l in links:
        text = await mgr.poll(l)
        failed = failed or not text.startswith("ok")
        done.append("%s: %s" % (l.name or l.address, text))
    if failed:
        raise ValueError("; ".join(done))
    return "; ".join(done)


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
        self.events = Events(self.server.base_dir, self.server.audit, lambda e: run_action(self.server, e))
        try:
            await self._loop()
        finally:
            self.events.stop()

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(20)
            await self.poll_qwk(time.time())
            try:
                filenews.tick(self.server)
                advert.tick(self.server)
                report.tick(self.server)
            except Exception:
                log.exception("Dateimeldung")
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
