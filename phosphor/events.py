"""Zeitgesteuerte Ereignisse aus `config/events.json`: eigene Programme zu einer Uhrzeit oder in festem Takt.

Wie bei Doors ist der Befehl eine Argumentliste (keine Shell) und läuft mit den Rechten der BBS. Die Datei wird bei
jeder Änderung neu gelesen; ein Neustart ist nicht nötig.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import signal
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

log = logging.getLogger("phosphor.events")
MAX_EVENTS = 50
MAX_TIMEOUT = 6 * 3600
MAX_OUTPUT = 2000          # so viel vom Ende der Ausgabe landet im Protokoll


def problem(e: Any) -> str:
    """Was stimmt an einem Eintrag nicht? "" = in Ordnung."""
    if not isinstance(e, dict):
        return "ist kein Objekt."
    if not str(e.get("name") or "").strip():
        return "name fehlt."
    cmd = e.get("command")
    if not (isinstance(cmd, list) and cmd and all(isinstance(c, str) for c in cmd)):
        return "command muss eine Liste von Texten sein."
    at, every = e.get("at"), e.get("every")
    if (at is None) == (every is None):
        return "genau eines von at (HH:MM) oder every (Minuten) angeben."
    if at is not None and not (isinstance(at, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at)):
        return "at muss HH:MM sein."
    if every is not None and not (type(every) is int and 1 <= every <= 10080):
        return "every muss eine Zahl von 1 bis 10080 sein."
    days = e.get("days")
    if days is not None and not (isinstance(days, list) and all(type(d) is int and 1 <= d <= 7 for d in days)):
        return "days ist eine Liste aus 1 (Montag) bis 7 (Sonntag)."
    timeout = e.get("timeout", 300)
    if not (type(timeout) is int and 1 <= timeout <= MAX_TIMEOUT):
        return "timeout muss zwischen 1 und %d Sekunden liegen." % MAX_TIMEOUT
    return ""


def parse(text: str) -> List[Dict[str, Any]]:
    """Alle Einträge prüfen; ValueError nennt den ersten Fehler."""
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ValueError("Kein gültiges JSON: %s" % exc)
    if not isinstance(data, list) or len(data) > MAX_EVENTS:
        raise ValueError("Die Datei muss eine Liste mit höchstens %d Einträgen sein." % MAX_EVENTS)
    names = set()
    for i, e in enumerate(data, 1):
        if problem(e):
            raise ValueError("Eintrag %d: %s" % (i, problem(e)))
        if e["name"] in names:
            raise ValueError("Eintrag %d: Der Name kommt doppelt vor." % i)
        names.add(e["name"])
    return data


class Events:
    def __init__(self, base_dir: Path, audit):
        self.base_dir, self.audit = Path(base_dir), audit
        self.entries: List[Dict[str, Any]] = []
        self._stamp: Any = None
        self.last: Dict[str, Any] = {}
        self.running: Dict[str, "asyncio.Task[Optional[int]]"] = {}

    def load(self) -> None:
        path = self.base_dir / "config" / "events.json"
        try:
            stamp = (path.stat().st_mtime_ns, path.stat().st_size)
        except OSError:
            self.entries, self._stamp = [], None
            return
        if stamp == self._stamp:
            return
        self._stamp = stamp
        try:
            self.entries = parse(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            self.entries = []
            log.error("events.json wird ignoriert: %s", exc)

    def due(self, now: float) -> List[Dict[str, Any]]:
        t = time.localtime(now)
        out = []
        for e in self.entries:
            name = e["name"]
            if not e.get("enabled", True) or name in self.running:
                continue
            if "days" in e and t.tm_wday + 1 not in e["days"]:
                continue
            if "at" in e:
                today = time.strftime("%Y-%m-%d", t)
                if e["at"] == time.strftime("%H:%M", t) and self.last.get(name) != today:
                    self.last[name] = today
                    out.append(e)
            else:                                        # der erste Lauf kommt erst nach einem vollen Abstand
                before = self.last.setdefault(name, now)
                if now - before >= e["every"] * 60:
                    self.last[name] = now
                    out.append(e)
        return out

    def tick(self, now: float) -> None:
        self.load()
        for e in self.due(now):
            task = asyncio.ensure_future(self.run(e))
            self.running[e["name"]] = task
            task.add_done_callback(lambda _t, n=e["name"]: self.running.pop(n, None))

    def stop(self) -> None:
        for task in list(self.running.values()):
            task.cancel()

    async def run(self, e: Dict[str, Any]) -> Optional[int]:
        """Ein Ereignis ausführen; liefert den Rückgabewert, None bei Startfehler oder Zeitüberschreitung."""
        name = str(e["name"])
        values = {"python": sys.executable, "dir": str(self.base_dir)}
        argv = [re.sub(r"\{(python|dir)\}", lambda m: values[m.group(1)], a) for a in e["command"]]
        env = {k: os.environ[k] for k in ("PATH", "LANG", "HOME", "SystemRoot") if k in os.environ}
        env["PHOSPHOR_DIR"] = str(self.base_dir)
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv, cwd=str(self.base_dir), env=env, stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, start_new_session=True)
        except (OSError, ValueError) as exc:
            log.error("Ereignis %s konnte nicht starten: %s", name, exc)
            self.audit("event %s failed to start" % name)
            return None
        tail = bytearray()

        async def collect() -> None:
            while True:
                chunk = await proc.stdout.read(4096)
                if not chunk:
                    break
                tail.extend(chunk)
                del tail[:-MAX_OUTPUT]
            await proc.wait()

        def kill() -> None:
            try:
                os.killpg(proc.pid, signal.SIGKILL) if hasattr(os, "killpg") else proc.kill()
            except (OSError, ProcessLookupError):
                pass
        try:
            await asyncio.wait_for(collect(), e.get("timeout", 300))
        except asyncio.TimeoutError:
            kill()
            await proc.wait()
            log.error("Ereignis %s nach %d s abgebrochen", name, e.get("timeout", 300))
            self.audit("event %s timed out" % name)
            return None
        except asyncio.CancelledError:
            kill()
            raise
        text = "".join(c for c in tail.decode("utf-8", "replace") if c.isprintable() or c == "\n").strip()
        log.info("Ereignis %s beendet (%s)%s", name, proc.returncode, "\n" + text if text else "")
        self.audit("event %s finished with %s" % (name, proc.returncode))
        return proc.returncode
