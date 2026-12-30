"""Verbindung zwischen der laufenden BBS und der Steuer-Oberfläche. Beide sind getrennte Prozesse und reden über Dateien in `data/`:

- `data/online.json`: die BBS schreibt alle paar Sekunden, wer gerade verbunden ist. Ist die Datei älter als `ONLINE_MAX_AGE` Sekunden
  oder gibt es den Prozess nicht mehr, gilt die BBS als nicht erreichbar.
- `data/control/poll-<hex>.json`: die Oberfläche bittet die BBS, einen FidoNet-Uplink jetzt anzurufen; `data/ftn/last_poll.json` hält
  fest, was dabei herauskam (auch bei den automatischen Anrufen).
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
POLL_FILE = re.compile(r"^poll-[0-9a-f]{16}\.json$")
EVENT_FILE = re.compile(r"^event-[0-9a-f]{16}\.json$")
CHAT_FILE = re.compile(r"^chat-[0-9a-f]{16}\.json$")
PANEL_MAX_AGE = 20.0             # so lange gilt das Backend als „offen“, nachdem es zuletzt nachgefragt hat
CHAT_OPS = ("answer", "say", "end")
POLL_MAX_AGE = 60.0              # ältere Abruf-Anfragen werden verworfen
POLL_RUNNING_MAX = 600.0         # ein Anruf, der so lange „läuft“, gilt als hängen geblieben


def online_path(base: Path) -> Path:
    return Path(base) / "data" / "online.json"


def control_dir(base: Path) -> Path:
    return Path(base) / "data" / "control"


def read_held(base) -> dict:
    """Zurückgehaltene Echo-Post aller Netze: {"total": Nachrichten, "tags": {ECHO: Anzahl}} (aus data/ftn/**/held/index.json)."""
    tags: dict = {}
    dropped: dict = {}
    root = Path(base) / "data" / "ftn"
    for p in [root / "held"] + sorted(root.glob("nets/*/held")):
        for name, into in (("index.json", tags), ("dropped.json", dropped)):
            try:
                for k, v in json.loads((p / name).read_text()).items():
                    into[str(k)] = into.get(str(k), 0) + int(v)
            except (OSError, ValueError, AttributeError, TypeError):
                continue
    return {"total": sum(tags.values()), "tags": tags, "dropped_total": sum(dropped.values()), "dropped": dropped}


def last_poll_path(base: Path) -> Path:
    return Path(base) / "data" / "ftn" / "last_poll.json"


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
        from . import sysopchat
        now = time.time() if now is None else now
        nodes = snapshot(self.server)
        calls = sysopchat.snapshot(self.server)
        body = json.dumps([nodes, calls], sort_keys=True)
        if body == self._last and now - self._at < REPUBLISH_SECONDS:
            return False
        _write(self.path, json.dumps({"pid": os.getpid(), "updated": now, "nodes": nodes, "calls": calls}, ensure_ascii=False))
        self._last, self._at = body, now
        return True

    def remove(self) -> None:
        try:
            self.path.unlink()
        except OSError:
            pass


def remember_poll(base: Path, address: Any, text: str, running: bool = False, now: Optional[float] = None) -> None:
    """Ergebnis des letzten Anrufs bei einem Uplink festhalten. Darf nie einen Anruf stören."""
    try:
        path = last_poll_path(base)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
        except (OSError, ValueError):
            data = {}
        data[str(address)] = {"time": time.time() if now is None else now, "text": str(text)[:300], "running": bool(running)}
        _write(path, json.dumps(data, ensure_ascii=False))
    except OSError:
        pass


def read_polls(base: Path, now: Optional[float] = None) -> Dict[str, Dict[str, Any]]:
    """Letzte Anrufe je Adresse. Ein „läuft“, das zu alt ist, gilt als beendet."""
    now = time.time() if now is None else now
    try:
        data = json.loads(last_poll_path(base).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out = {}
    for addr, row in (data.items() if isinstance(data, dict) else []):
        if not isinstance(row, dict):
            continue
        running = bool(row.get("running")) and 0 <= now - float(row.get("time") or 0) <= POLL_RUNNING_MAX
        out[str(addr)] = {"time": row.get("time"), "text": str(row.get("text", "")), "running": running}
    return out


def next_poll_path(base: Path) -> Path:
    return Path(base) / "data" / "ftn" / "next_poll.json"


def read_next(base: Path) -> Dict[str, float]:
    """Nächste geplante Anrufe je Adresse (Zeitpunkt), so wie die laufende BBS sie vorgemerkt hat."""
    try:
        data = json.loads(next_poll_path(base).read_text(encoding="utf-8"))
        return {str(k): float(v) for k, v in data.items()}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def remember_next(base: Path, address: Any, due: float) -> None:
    try:
        data = read_next(base)
        data[str(address)] = due
        _write(next_poll_path(base), json.dumps(data))
    except OSError:
        pass


def request_poll(base: Path, address: Any) -> str:
    """Eine Abruf-Anfrage ablegen. Wirft ValueError, wenn die BBS nicht läuft."""
    from .ftn import Addr
    try:
        addr = str(Addr.parse(str(address)))
    except ValueError:
        raise ValueError("Ungültige Adresse.")
    if not read_online(base)["running"]:
        raise ValueError("Die BBS läuft nicht. Starte sie zuerst, der Anruf kommt aus der laufenden BBS.")
    if read_polls(base).get(addr, {}).get("running"):
        raise ValueError("Bei dieser Gegenstelle läuft gerade ein Anruf.")
    path = control_dir(base) / ("poll-%s.json" % secrets.token_hex(8))
    _write(path, json.dumps({"address": addr, "time": time.time()}))
    remember_poll(base, addr, "angefordert", running=True)
    return "Anruf angefordert. Die BBS startet ihn innerhalb von zwei Sekunden."


def request_event(base: Path, name: Any) -> str:
    """„Jetzt ausführen“ eines Ereignisses anfordern; die laufende BBS übernimmt das."""
    if not read_online(base)["running"]:
        raise ValueError("Die BBS läuft nicht. Starte sie zuerst, das Ereignis läuft in der laufenden BBS.")
    path = control_dir(base) / ("event-%s.json" % secrets.token_hex(8))
    _write(path, json.dumps({"name": str(name)[:100], "time": time.time()}))
    return "Angefordert. Die BBS startet das Ereignis innerhalb von wenigen Sekunden."


def process_events(server, now: Optional[float] = None) -> int:
    folder = control_dir(server.base_dir)
    now = time.time() if now is None else now
    try:
        names = sorted(p for p in os.listdir(str(folder)) if EVENT_FILE.match(p))[:MAX_REQUESTS]
    except OSError:
        return 0
    started = 0
    for fname in names:
        path = folder / fname
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            fresh = now - float(data.get("time", 0)) <= POLL_MAX_AGE
            name = str(data.get("name", ""))
        except (OSError, ValueError, TypeError, AttributeError):
            fresh, name = False, ""
        try:
            path.unlink()
        except OSError:
            pass
        events = getattr(getattr(server, "scheduler", None), "events", None)
        if fresh and name and events is not None and events.run_now(name):
            server.audit("control: event %s started on request of the control panel" % name)
            started += 1
    return started


def _stale_reason(server, link) -> str:
    """Steht in ftn.json inzwischen etwas anderes als das, womit die laufende BBS arbeitet? Dann den Neustart nahelegen,
    statt mit der alten Einstellung anzurufen und eine verwirrende Meldung zu liefern."""
    from .ftn import FtnConfig
    try:
        saved = FtnConfig.load(server.base_dir / "config" / "ftn.json")
    except (OSError, ValueError):
        return ""
    now = next((l for c in [saved] + saved.networks for l in c.links if l.address == link.address), None)
    if now is None:
        return "diese Gegenstelle steht nicht mehr in ftn.json. Die BBS neu starten."
    changed = [name for name, a, b in (("Rechner", now.host, link.host), ("Port", now.port, link.port), ("TLS", now.tls, link.tls),
                                       ("Passwort", now.password, link.password)) if a != b]
    if changed:
        return "gespeichert, aber die laufende BBS arbeitet noch mit der alten Einstellung (%s). Die BBS neu starten." % ", ".join(changed)
    return ""


async def process_polls(server, now: Optional[float] = None) -> int:
    """Abruf-Anfragen der Oberfläche abarbeiten. Der Anruf selbst läuft im Hintergrund weiter."""
    folder = control_dir(server.base_dir)
    now = time.time() if now is None else now
    try:
        names = sorted(p for p in os.listdir(str(folder)) if POLL_FILE.match(p))[:MAX_REQUESTS]
    except OSError:
        return 0
    started = 0
    for name in names:
        path = folder / name
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            fresh = now - float(data.get("time", 0)) <= POLL_MAX_AGE
            address = str(data.get("address", ""))
        except (OSError, ValueError, TypeError, AttributeError):
            fresh, address = False, ""
        try:
            path.unlink()
        except OSError:
            pass
        if not (fresh and address):
            continue
        mgr = getattr(server, "ftn", None)
        link = next((l for l in mgr.all_links() if str(l.address) == address), None) if mgr else None
        if link is None:
            remember_poll(server.base_dir, address, "failed: diese Gegenstelle kennt die laufende BBS noch nicht (gespeichert, aber nicht neu gestartet?)")
            continue
        stale = _stale_reason(server, link)
        if stale:
            remember_poll(server.base_dir, address, "failed: " + stale)
            continue
        server.audit("control: poll %s on request of the control panel" % address)
        task = asyncio.ensure_future(mgr.poll(link))
        mgr._crash_tasks.add(task)
        task.add_done_callback(mgr._crash_tasks.discard)
        started += 1
    return started


def panel_path(base: Path) -> Path:
    return control_dir(base) / "panel.json"


def touch_panel(base: Path) -> None:
    """Das Backend meldet: es ist offen (es fragt gerade nach Rufen). Damit lassen sich Sysop-Rufe auch annehmen, wenn niemand im Terminal ist."""
    try:
        _write(panel_path(base), json.dumps({"time": time.time()}))
    except OSError:
        pass


def panel_alive(base: Path, now: Optional[float] = None) -> bool:
    now = time.time() if now is None else now
    try:
        return 0 <= now - float(json.loads(panel_path(base).read_text(encoding="utf-8"))["time"]) <= PANEL_MAX_AGE
    except (OSError, ValueError, KeyError, TypeError):
        return False


def process_chat(server, now: Optional[float] = None) -> int:
    """Anfragen des Backends zum Sysop-Chat (annehmen, sprechen, beenden) abarbeiten."""
    from . import sysopchat
    folder = control_dir(server.base_dir)
    now = time.time() if now is None else now
    try:
        names = sorted(p for p in os.listdir(str(folder)) if CHAT_FILE.match(p))[:MAX_REQUESTS]
    except OSError:
        return 0
    done = 0
    for fname in names:
        path = folder / fname
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            ok = (now - float(data.get("time", 0)) <= POLL_MAX_AGE and data.get("op") in CHAT_OPS
                  and isinstance(data.get("id"), str) and isinstance(data.get("text", ""), str))
        except (OSError, ValueError, TypeError, AttributeError):
            ok, data = False, {}
        try:
            path.unlink()
        except OSError:
            pass
        if ok:
            sysopchat.web_request(server, data["op"], data["id"], data.get("text", ""))
            done += 1
    return done


def read_calls(base: Path, now: Optional[float] = None) -> List[Dict[str, Any]]:
    """Die Sysop-Rufe aus online.json (leer, wenn die BBS nicht läuft)."""
    now = time.time() if now is None else now
    try:
        data = json.loads(online_path(base).read_text(encoding="utf-8"))
        age = now - float(data["updated"])
        calls = [c for c in data.get("calls", []) if isinstance(c, dict)]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    return calls if 0 <= age <= ONLINE_MAX_AGE and _alive(data.get("pid")) else []


def request_chat(base: Path, op: Any, cid: Any, text: Any = "") -> str:
    if op not in CHAT_OPS or not isinstance(cid, str) or not re.fullmatch(r"[0-9a-f]{8}", cid):
        raise ValueError("Ungültige Anfrage.")
    if not isinstance(text, str) or len(text) > 400:
        raise ValueError("Der Text ist zu lang.")
    if not read_online(base)["running"]:
        raise ValueError("Die BBS läuft nicht.")
    _write(control_dir(base) / ("chat-%s.json" % secrets.token_hex(8)), json.dumps({"op": op, "id": cid, "text": text, "time": time.time()}))
    return "ok"


async def process(server, now: Optional[float] = None) -> int:
    """Anfragen der Oberfläche abarbeiten: Anrufe starten, Anrufer trennen. Gibt die Zahl der getrennten Anrufer zurück."""
    await process_polls(server, now)
    process_events(server, now)
    process_chat(server, now)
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
