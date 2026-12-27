"""Zeitgesteuerte Ereignisse aus `config/events.json`: eingebaute Aktionen oder eigene Programme zu einer Uhrzeit, in festem Takt oder auf ein Signal (Semaphore-Datei) hin.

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
# Eingebaute Aktionen (statt eines Programms): Name -> Beschreibung für die Oberfläche
ACTIONS = {"backup": "Sicherung", "cleanup": "Wartung", "purge": "Bereinigung", "massupload": "Mass-Upload", "filenews": "Neue Dateien melden", "advert": "Werbetext verteilen", "poll": "Uplinks abrufen",
           "areafix": "AreaFix: Brettliste anfordern", "filefix": "FileFix: Bereichsliste anfordern",
           "notice": "Durchsage an alle", "post": "Textdatei in ein Brett posten", "logoff": "Anrufer warnen und abmelden"}
# Was die Aktion tut, in einem Satz (für die Oberfläche)
ACTION_HELP = {
    "backup": "Packt Datenbank, Konfiguration und Themes (je nach Einstellung auch Dateien) in ein Archiv unter data/backups.",
    "cleanup": "Entfernt alte Anruf-Einträge, liegengebliebene temporäre und verwaiste Dateien und prüft, ob alle Dateien erreichbar sind.",
    "purge": "Löscht Nachrichten nach den Aufbewahrungsregeln, bereinigt inaktive Konten und stuft abgelaufene Konten herab.",
    "filenews": "Schreibt sofort die Meldung über neue Dateien in die eingestellten Bretter.",
    "advert": "Schreibt sofort den Werbetext in die eingestellten Bretter.",
    "massupload": "Trägt neue Dateien aus den Ordnern der Dateibereiche in die Filebase ein.",
    "poll": "Ruft die Uplinks an, holt neue Post und Dateien ab und schickt ausgehende Post.",
    "areafix": "Fordert bei einer Gegenstelle die Liste der Bretter an (%LIST); sie geht beim nächsten Abruf raus, die Antwort liefert Beschreibungen.",
    "filefix": "Wie AreaFix, für die Dateibereiche.",
    "post": "Schreibt eine Textdatei aus dem Ordner textfiles als Nachricht in ein Brett (bei Echobrettern geht sie mit raus).",
    "notice": "Schreibt deinen Text allen Anrufern, die gerade online sind; er erscheint beim nächsten Menü.",
    "logoff": "Warnt alle Anrufer und trennt sie nach der Warnzeit. Sysops bleiben verbunden.",
}

# Signale, die die BBS selbst setzt (nur wenn ein Ereignis darauf wartet)
SIGNALS = {
    "message.new": "Ein Anrufer hat eine öffentliche Nachricht geschrieben.",
    "mail.new": "Ein Anrufer hat eine private Mail oder Netmail geschrieben.",
    "mail.in": "Beim Einlesen sind Pakete eines Uplinks angekommen.",
    "upload.new": "Eine Datei wurde hochgeladen.",
    "user.new": "Ein neuer Benutzer hat sich angemeldet.",
}
EMIT_SIGNALS = {"message_posted": "message.new", "mail_sent": "mail.new", "file_uploaded": "upload.new", "user_registered": "user.new"}
NAME = r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,63}"
_TOKEN = re.compile(r"\s*(%s|[()|&!])" % NAME)


def expression(text: str):
    """Ausdruck aus Signalnamen mit | (oder), & (und), ! (nicht) und Klammern.

    Liefert (prüfe(vorhandene Namen) -> bool, Namen ohne Verneinung). ValueError bei Fehlern.
    """
    text = text.strip()
    tokens, pos = [], 0
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m or len(tokens) >= 40:
            raise ValueError("Zeichen oder Länge nicht erlaubt")
        tokens.append(m.group(1))
        pos = m.end()
    wanted: set = set()
    tokens.reverse()

    def either(negated):
        parts = [both(negated)]
        while tokens and tokens[-1] == "|":
            tokens.pop()
            parts.append(both(negated))
        return lambda have: any(p(have) for p in parts)

    def both(negated):
        parts = [single(negated)]
        while tokens and tokens[-1] in ("&", "!"):           # „a!b“ heißt wie bei Mystic: a und nicht b
            if tokens[-1] == "&":
                tokens.pop()
            parts.append(single(negated))
        return lambda have: all(p(have) for p in parts)

    def single(negated):
        if not tokens:
            raise ValueError("unvollständig")
        t = tokens.pop()
        if t == "!":
            inner = single(not negated)
            return lambda have: not inner(have)
        if t == "(":
            inner = either(negated)
            if not tokens or tokens.pop() != ")":
                raise ValueError("Klammer fehlt")
            return inner
        if t in (")", "|", "&"):
            raise ValueError("unerwartetes %s" % t)
        if not negated:
            wanted.add(t)
        return lambda have: t in have

    test = either(False)
    if tokens:
        raise ValueError("unerwartetes %s" % tokens[-1])
    if test(set()):
        raise ValueError("der Ausdruck wäre auch ohne jedes Signal wahr")
    return test, wanted


def semaphore_dir(base_dir: Path) -> Path:
    return Path(base_dir) / "data" / "semaphores"


def set_signal(base_dir: Path, name: str) -> bool:
    """Signaldatei anlegen. False bei ungültigem Namen oder Schreibfehler."""
    if not re.fullmatch(NAME, name):
        return False
    try:
        folder = semaphore_dir(base_dir)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).touch()
        return True
    except OSError:
        log.warning("Signal %s konnte nicht gesetzt werden", name)
        return False


def clear_signal(base_dir: Path, name: str) -> None:
    if re.fullmatch(NAME, name):
        try:
            (semaphore_dir(base_dir) / name).unlink()
        except OSError:
            pass


def signal_if_wanted(base_dir: Path, name: str) -> bool:
    """Signal der BBS selbst: nur setzen, wenn ein aktives Ereignis darauf wartet (sonst blieben Dateien liegen)."""
    try:
        entries = parse((Path(base_dir) / "config" / "events.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    for e in entries:
        if e.get("enabled", True) and e.get("semaphore") and name in expression(e["semaphore"])[1]:
            return set_signal(base_dir, name)
    return False


def problem(e: Any) -> str:
    """Was stimmt an einem Eintrag nicht? "" = in Ordnung."""
    if not isinstance(e, dict):
        return "ist kein Objekt."
    if not str(e.get("name") or "").strip():
        return "name fehlt."
    cmd, action = e.get("command"), e.get("action")
    if (cmd is None) == (action is None):
        return "genau eines von command (Programm) oder action (eingebaute Aktion) angeben."
    if cmd is not None and not commands(cmd):
        return "command muss eine Liste von Texten sein (oder bis zu 10 solcher Listen, die nacheinander laufen)."
    if action in ("areafix", "filefix") and not str(e.get("address") or "").strip():
        return "%s braucht address (die Gegenstelle)." % action
    if action == "notice" and not str(e.get("text") or "").strip():
        return "notice braucht text."
    if action == "post":
        if not all(str(e.get(k) or "").strip() for k in ("area", "file", "subject")):
            return "post braucht area (Brett), file (Datei in textfiles) und subject (Betreff)."
        if not re.fullmatch(NAME, str(e["file"])):
            return "file ist ein Dateiname in textfiles, ohne Ordner."
    warn = e.get("warn", 5)
    if not (type(warn) is int and 0 <= warn <= 60):
        return "warn ist die Warnzeit in Minuten (0 bis 60)."
    if not isinstance(e.get("catch_up", False), bool):
        return "catch_up muss true oder false sein."
    if action is not None and action not in ACTIONS:
        return "action muss eine von %s sein." % ", ".join(ACTIONS)
    if not isinstance(e.get("address", ""), str):
        return "address muss ein Text sein."
    at, every, semaphore, hourly = e.get("at"), e.get("every"), e.get("semaphore"), e.get("hourly")
    if sum(x is not None for x in (at, every, semaphore, hourly)) != 1:
        return "genau eines von at (HH:MM), every (Minuten), hourly (Minute) oder semaphore (Signal) angeben."
    if hourly is not None and not (type(hourly) is int and 0 <= hourly <= 59):
        return "hourly ist die Minute der Stunde (0 bis 59)."
    if semaphore is not None:
        if not isinstance(semaphore, str):
            return "semaphore muss ein Text sein."
        try:
            expression(semaphore)
        except ValueError as exc:
            return "semaphore: %s." % exc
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


def commands(cmd: Any) -> List[List[str]]:
    """`command` als Liste von Programmaufrufen; leer, wenn die Form nicht stimmt."""
    def argv(x):
        return isinstance(x, list) and bool(x) and all(isinstance(c, str) for c in x)
    if argv(cmd):
        return [cmd]
    return cmd if isinstance(cmd, list) and 0 < len(cmd) <= 10 and all(argv(x) for x in cmd) else []


def occurrence(e: Dict[str, Any], now: float, step: int) -> Optional[float]:
    """Nächster (step=1) oder letzter (step=-1) Termin eines at-/hourly-Eintrags ab/bis `now`, unter Beachtung von days."""
    t, days = time.localtime(now), e.get("days")
    for i in range(0, 9 * 24 if "hourly" in e else 9):
        if "hourly" in e:
            when = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, t.tm_hour + i * step, e["hourly"], 0, 0, 0, -1))
        else:
            when = time.mktime((t.tm_year, t.tm_mon, t.tm_mday + i * step, int(e["at"][:2]), int(e["at"][3:]), 0, 0, 0, -1))
        in_time = when > now if step > 0 else when <= now
        if in_time and (days is None or time.localtime(when).tm_wday + 1 in days):
            return when
    return None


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


def state_file(base_dir: Path) -> Path:
    return Path(base_dir) / "data" / "events_state.json"


def next_file(base_dir: Path) -> Path:
    return Path(base_dir) / "data" / "events_next.json"


def read_next(base_dir: Path) -> Dict[str, int]:
    """Nächster geplanter Lauf je Ereignis (Unix-Zeit), wie ihn die laufende BBS zuletzt berechnet hat."""
    try:
        data = json.loads(next_file(base_dir).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def read_state(base_dir: Path) -> Dict[str, Any]:
    """Letzter Lauf je Ereignis: {Name: {time, status, text}}. status ist running, ok oder failed."""
    try:
        data = json.loads(state_file(base_dir).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


class Events:
    def __init__(self, base_dir: Path, audit, runner=None):
        self.base_dir, self.audit = Path(base_dir), audit
        self.runner = runner                                  # führt eine eingebaute Aktion aus: runner(Eintrag) -> Text
        self.entries: List[Dict[str, Any]] = []
        self._stamp: Any = None
        self.last: Dict[str, Any] = {}
        self.running: Dict[str, "asyncio.Task[Optional[int]]"] = {}
        self._next: Optional[Dict[str, int]] = None
        self._caught: set = set()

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
        try:
            have = {p.name for p in semaphore_dir(self.base_dir).iterdir() if p.is_file()}
        except OSError:
            have = set()
        consumed: set = set()
        for e in self.entries:
            name = e["name"]
            if not e.get("enabled", True) or name in self.running:
                continue
            if "days" in e and t.tm_wday + 1 not in e["days"]:
                continue
            if e.get("catch_up") and ("at" in e or "hourly" in e) and name not in self._caught:
                self._caught.add(name)                   # einmal nach dem Start: ist ein Termin verstrichen?
                missed, state = occurrence(e, now, -1), read_state(self.base_dir).get(name)
                if missed is not None and state and state.get("time", 0) < missed and now - missed >= 60:
                    out.append(e)
                    continue
            if "semaphore" in e:
                test, wanted = expression(e["semaphore"])
                if test(have):
                    consumed |= wanted & have
                    out.append(e)
            elif "hourly" in e:
                hour = time.strftime("%Y-%m-%d %H", t)
                if e["hourly"] == t.tm_min and self.last.get(name) != hour:
                    self.last[name] = hour
                    out.append(e)
            elif "at" in e:
                today = time.strftime("%Y-%m-%d", t)
                if e["at"] == time.strftime("%H:%M", t) and self.last.get(name) != today:
                    self.last[name] = today
                    out.append(e)
            else:                                        # der erste Lauf kommt erst nach einem vollen Abstand
                before = self.last.setdefault(name, now)
                if now - before >= e["every"] * 60:
                    self.last[name] = now
                    out.append(e)
        for signal_name in consumed:                     # erst nach allen Prüfungen: zwei Ereignisse dürfen dasselbe Signal nutzen
            try:
                (semaphore_dir(self.base_dir) / signal_name).unlink()
            except OSError:
                pass
        return out

    def tick(self, now: float) -> None:
        self.load()
        for e in self.due(now):
            self.start(e)
        self.publish_next(now)

    def next_run(self, e: Dict[str, Any], now: float) -> Optional[float]:
        """Wann ist das Ereignis das nächste Mal dran? None, wenn es abgeschaltet ist oder nie."""
        days = e.get("days")
        if not e.get("enabled", True) or days == [] or "semaphore" in e:
            return None
        if "at" in e or "hourly" in e:
            t = time.localtime(now)
            if "at" in e and e["at"] == time.strftime("%H:%M", t) and self.last.get(e["name"]) != time.strftime("%Y-%m-%d", t):
                return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, 0, 0, 0, -1))
            if "hourly" in e and e["hourly"] == t.tm_min and self.last.get(e["name"]) != time.strftime("%Y-%m-%d %H", t):
                return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, 0, 0, 0, -1))
            return occurrence(e, now, 1)
        when = max(now, self.last.get(e["name"], now) + e["every"] * 60)
        for _ in range(8):
            t = time.localtime(when)
            if days is None or t.tm_wday + 1 in days:
                return when
            when = time.mktime((t.tm_year, t.tm_mon, t.tm_mday + 1, 0, 0, 0, 0, 0, -1))
        return None

    def publish_next(self, now: float) -> None:
        data = {}
        for e in self.entries:
            when = self.next_run(e, now)
            if when is not None:
                data[e["name"]] = int(when)
        if data == self._next:
            return
        try:
            path = next_file(self.base_dir)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data), encoding="utf-8")
            os.replace(tmp, path)
            self._next = data
        except OSError:
            log.warning("events_next.json konnte nicht geschrieben werden")

    def start(self, e: Dict[str, Any]) -> None:
        task = asyncio.ensure_future(self.run(e))
        self.running[e["name"]] = task
        task.add_done_callback(lambda _t, n=e["name"]: self.running.pop(n, None))

    def run_now(self, name: str) -> bool:
        """Von Hand aus der Oberfläche: auch ein abgeschaltetes Ereignis, aber nie doppelt zugleich."""
        self.load()
        e = next((x for x in self.entries if x["name"] == name), None)
        if e is None or name in self.running:
            return False
        self.start(e)
        return True

    def note(self, name: str, status: str, text: str = "") -> None:
        data = read_state(self.base_dir)
        data[name] = {"time": int(time.time()), "status": status, "text": text[:300]}
        known = {x["name"] for x in self.entries} | {name}
        try:
            path = state_file(self.base_dir)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps({k: v for k, v in data.items() if k in known}, indent=1), encoding="utf-8")
            os.replace(tmp, path)
        except OSError:
            log.warning("events_state.json konnte nicht geschrieben werden")

    def stop(self) -> None:
        for task in list(self.running.values()):
            task.cancel()

    async def run(self, e: Dict[str, Any]) -> Optional[int]:
        """Ein Ereignis ausführen; liefert den Rückgabewert, None bei Startfehler oder Zeitüberschreitung."""
        name = str(e["name"])
        self.note(name, "running")
        if e.get("action"):
            return await self.run_action(e)
        result: Optional[int] = None
        for command in commands(e["command"]):              # nacheinander; beim ersten Fehlschlag ist Schluss
            result = await self.run_program(e, command)
            if result != 0:
                break
        return result

    async def run_program(self, e: Dict[str, Any], command: List[str]) -> Optional[int]:
        name = str(e["name"])
        values = {"python": sys.executable, "dir": str(self.base_dir)}
        argv = [re.sub(r"\{(python|dir)\}", lambda m: values[m.group(1)], a) for a in command]
        env = {k: os.environ[k] for k in ("PATH", "LANG", "HOME", "SystemRoot") if k in os.environ}
        env["PHOSPHOR_DIR"] = str(self.base_dir)
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv, cwd=str(self.base_dir), env=env, stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, start_new_session=True)
        except (OSError, ValueError) as exc:
            log.error("Ereignis %s konnte nicht starten: %s", name, exc)
            self.audit("event %s failed to start" % name)
            self.note(name, "failed", "konnte nicht starten: %s" % exc)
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
            self.note(name, "failed", "nach %d s abgebrochen" % e.get("timeout", 300))
            return None
        except asyncio.CancelledError:
            kill()
            raise
        text = "".join(c for c in tail.decode("utf-8", "replace") if c.isprintable() or c == "\n").strip()
        log.info("Ereignis %s beendet (%s)%s", name, proc.returncode, "\n" + text if text else "")
        self.audit("event %s finished with %s" % (name, proc.returncode))
        last = text.splitlines()[-1] if text else ""
        self.note(name, "ok" if proc.returncode == 0 else "failed", ("Rückgabewert %s. " % proc.returncode if proc.returncode else "") + last)
        return proc.returncode

    async def run_action(self, e: Dict[str, Any]) -> Optional[int]:
        """Eine eingebaute Aktion ausführen; 0 = gelungen, None = Fehler oder Zeitüberschreitung."""
        name, action = str(e["name"]), str(e["action"])
        if self.runner is None:
            self.note(name, "failed", "diese BBS kann die Aktion nicht ausführen")
            return None
        try:
            limit = e.get("timeout", 300) + (e.get("warn", 5) * 60 if action == "logoff" else 0)
            result = await asyncio.wait_for(self.runner(e), limit)
        except asyncio.TimeoutError:
            log.error("Ereignis %s nach %d s abgebrochen", name, e.get("timeout", 300))
            self.audit("event %s timed out" % name)
            self.note(name, "failed", "nach %d s abgebrochen" % e.get("timeout", 300))
            return None
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.exception("Ereignis %s (%s) fehlgeschlagen", name, action)
            self.audit("event %s failed" % name)
            self.note(name, "failed", str(exc))
            return None
        self.audit("event %s finished (%s)" % (name, action))
        self.note(name, "ok", str(result or ""))
        return 0
