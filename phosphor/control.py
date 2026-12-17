"""Verbindung zwischen der laufenden BBS und der Steuer-Oberfläche. Beide sind getrennte Prozesse und reden über Dateien in `data/`:

- `data/online.json`: die BBS schreibt alle paar Sekunden, wer gerade verbunden ist. Ist die Datei älter als `ONLINE_MAX_AGE` Sekunden
  oder gibt es den Prozess nicht mehr, gilt die BBS als nicht erreichbar.
- `data/control/kick-<hex>.json`: die Oberfläche legt eine Anfrage ab, einen Anrufer zu trennen. Die BBS prüft sie (Node und Handle
  müssen noch zusammenpassen, damit nicht der falsche Anrufer getroffen wird, wenn ein Node inzwischen neu belegt ist) und löscht sie.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

ONLINE_MAX_AGE = 10.0            # so alt darf online.json höchstens sein
REPUBLISH_SECONDS = 5.0          # auch ohne Änderung mindestens so oft neu schreiben (Lebenszeichen)
KICK_MAX_AGE = 60.0              # ältere Trennen-Anfragen werden verworfen
KICK_FILE = re.compile(r"^kick-[0-9a-f]{16}\.json$")
MAX_REQUESTS = 50


def online_path(base: Path) -> Path:
    return Path(base) / "data" / "online.json"


def control_dir(base: Path) -> Path:
    return Path(base) / "data" / "control"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(str(tmp), str(path))


# --- BBS-Seite ---------------------------------------------------------------------------------------------------
def snapshot(server) -> List[Dict[str, Any]]:
    nodes = []
    for node, sess in sorted(server.nodes.items()):
        user = sess.user
        nodes.append({"node": node, "handle": user["handle"] if user else None, "level": sess.level,
                      "via": getattr(sess, "via", "telnet"), "ip": sess.ip, "since": int(sess.since),
                      "activity": sess.activity or "", "invisible": bool(user and user.get("invisible"))})
    return nodes


class Publisher:
    """Schreibt `online.json`, aber nur bei Änderung oder alle `REPUBLISH_SECONDS`."""

    def __init__(self, server):
        self.server = server
        self.path = online_path(server.base_dir)
        self._last: Optional[str] = None
        self._at = 0.0

    def publish(self, now: Optional[float] = None) -> bool:
        now = time.time() if now is None else now
        nodes = snapshot(self.server)
        body = json.dumps(nodes, sort_keys=True)
        if body == self._last and now - self._at < REPUBLISH_SECONDS:
            return False
        _write(self.path, json.dumps({"pid": os.getpid(), "updated": now, "nodes": nodes}, ensure_ascii=False))
        self._last, self._at = body, now
        return True

    def remove(self) -> None:
        try:
            self.path.unlink()
        except OSError:
            pass


async def process(server, now: Optional[float] = None) -> int:
    """Trennen-Anfragen der Oberfläche abarbeiten. Gibt die Zahl der getrennten Anrufer zurück."""
    folder = control_dir(server.base_dir)
    now = time.time() if now is None else now
    try:
        names = sorted(p for p in os.listdir(str(folder)) if KICK_FILE.match(p))[:MAX_REQUESTS]
    except OSError:
        return 0
    done = 0
    for name in names:
        path = folder / name
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            fresh = now - float(data.get("time", 0)) <= KICK_MAX_AGE
            node, handle = data.get("node"), data.get("handle")
            valid = isinstance(node, int) and not isinstance(node, bool) and (handle is None or isinstance(handle, str))
        except (OSError, ValueError, TypeError, AttributeError):
            fresh, valid = False, False
        try:
            path.unlink()
        except OSError:
            pass
        if not (fresh and valid):
            continue
        sess = server.nodes.get(node)
        if sess is None:
            continue
        current = sess.user["handle"] if sess.user else None
        if current != handle:                                   # Node ist inzwischen anders belegt: niemanden trennen
            server.audit("control: kick node %d skipped (handle changed)" % node)
            continue
        server.audit("control: kicked node %d (%s) on request of the control panel" % (node, current or "not logged in"))
        await server._disconnect(sess, "login.kicked")
        done += 1
    return done


# --- Seite der Oberfläche ----------------------------------------------------------------------------------------
def _alive(pid: Any) -> bool:
    if not isinstance(pid, int) or pid <= 0 or not hasattr(os, "kill") or os.name == "nt":
        return True                                             # unter Windows nicht prüfbar: dem Zeitstempel vertrauen
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def read_online(base: Path, now: Optional[float] = None) -> Dict[str, Any]:
    now = time.time() if now is None else now
    try:
        data = json.loads(online_path(base).read_text(encoding="utf-8"))
        age = now - float(data["updated"])
        nodes = [n for n in data["nodes"] if isinstance(n, dict)]
    except (OSError, ValueError, KeyError, TypeError):
        return {"running": False, "nodes": [], "age": None, "pid": None}
    running = 0 <= age <= ONLINE_MAX_AGE and _alive(data.get("pid"))
    return {"running": running, "nodes": nodes if running else [], "age": round(age, 1), "pid": data.get("pid") if running else None}


def request_kick(base: Path, node: Any, handle: Any) -> str:
    """Eine Trennen-Anfrage ablegen. Wirft ValueError, wenn die BBS nicht läuft oder der Anrufer nicht mehr verbunden ist."""
    if isinstance(node, bool) or not isinstance(node, int):
        raise ValueError("Node-Nummer fehlt.")
    if handle is not None and (not isinstance(handle, str) or len(handle) > 60):
        raise ValueError("Ungültiger Name.")
    state = read_online(base)
    if not state["running"]:
        raise ValueError("Die BBS läuft nicht, es gibt niemanden zu trennen.")
    match = [n for n in state["nodes"] if n.get("node") == node and n.get("handle") == handle]
    if not match:
        raise ValueError("Dieser Anrufer ist nicht mehr verbunden.")
    path = control_dir(base) / ("kick-%s.json" % secrets.token_hex(8))
    _write(path, json.dumps({"node": node, "handle": handle, "time": time.time()}))
    return "Trennen angefordert. Die BBS führt es innerhalb von zwei Sekunden aus."
