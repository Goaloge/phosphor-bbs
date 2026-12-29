"""Doors: externe Programme (Spiele, Tools) im BBS starten.

Definition in `config/doors.json`, eine Liste von Einträgen:

    [{"key": "G", "name": "Zahlenraten", "command": ["{python}", "-m", "phosphor.doors_examples.guess"],
      "level": 10, "pty": false, "encoding": "utf8", "max_minutes": 30, "cwd": ""}]

- `command` ist eine Argumentliste (keine Shell!). Platzhalter: {python} {node} {handle} {dir} {dropfile} {chain}
  {door32}. `{dir}` ist ein eigenes Arbeitsverzeichnis pro Node und Anruf; dort liegen DOOR.SYS,
  DOOR32.SYS und DOOR.JSON.
- `socket: true` (nur macOS/Linux): das Programm bekommt keine Pipes, sondern ein Socket-Handle, dessen Nummer in
  DOOR32.SYS (Zeile 2) und als `{socket}` steht. So starten Door32-Programme, die ein Handle erwarten (zum Beispiel uMRC).
- `pty: true` startet das Programm an einem Pseudo-Terminal (nur macOS/Linux), nötig für Programme mit
  curses. Sonst läuft es mit Pipes (überall).
- `echo`: bei Pipe-Doors (Standard: an) schreibt das BBS die Eingabe mit; bei `pty` übernimmt das Pseudo-Terminal.
- `encoding`: "utf8" (Standard) oder "cp437" - die Ausgabe wird auf den Zeichensatz des Anrufers umgesetzt.
- Das Programm bekommt eine minimale Umgebung (PATH, TERM, LANG und PHOSPHOR_*), nicht die des BBS.
DOS-Doors (`"type": "dos"`) laufen in DOSBox-X: `dos_dir` wird als Laufwerk C: eingehängt, `dos_command` (eine oder
mehrere Zeilen, Platzhalter {node} {drop}) startet das Spiel. COM1 ist ein virtuelles Modem, das sich mit einem
Port auf 127.0.0.1 verbindet; das BBS reicht die Daten an den Anrufer weiter. DOOR.SYS, DOOR32.SYS, CHAIN.TXT und DORINFO1.DEF
liegen in C:\\NODE<n>. `single: true` lässt nur einen Anrufer zur Zeit hinein, `window: true` zeigt das Fenster.

Doors laufen mit den Rechten des BBS-Prozesses und sind nur für vertrauenswürdige Programme gedacht.
"""
from __future__ import annotations

import asyncio
import codecs
import json
import logging
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import points, rlogin
from . import barcolor, choice
from .menus import LogoutRequest, action, run_menu
from .telnet import Disconnected, IdleTimeout
from .terminal import esc

log = logging.getLogger("phosphor.doors")
try:
    import pty as _pty
except ImportError:                                   # Windows
    _pty = None


def load_doors(base_dir: Path) -> List[Dict[str, Any]]:
    path = Path(base_dir) / "config" / "doors.json"
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log.exception("doors.json ist ungültig")
        return []
    doors = []
    for d in data if isinstance(data, list) else []:
        if isinstance(d, dict) and str(d.get("key", "")).isalnum() and d.get("name") and not door_problem(d):
            doors.append(d)
        else:
            log.error("Door-Eintrag übersprungen: %r", d)
    return doors


def door_problem(d: Dict[str, Any]) -> str:
    """Was fehlt dem Eintrag zum Starten? "" = nichts."""
    if d.get("type") == "dos":
        if not str(d.get("dos_dir") or "").strip():
            return "dos_dir (Spielordner) fehlt."
        if not str(d.get("dos_command") or "").strip():
            return "dos_command (Startbefehl) fehlt."
        return ""
    if d.get("type") == "rlogin":
        return rlogin.problem(d)
    cmd = d.get("command")
    if not (isinstance(cmd, list) and cmd and all(isinstance(c, str) for c in cmd)):
        return "command muss eine Liste von Texten sein."
    return ""


def game_dir(value: str, base) -> Path:
    """Spielordner einer DOS-Door. Relative Angaben gelten ab dem Instanzordner. Ein voller Pfad, den es nicht gibt
    (Sicherung von einem anderen Rechner), wird ab `doors/` im Instanzordner gesucht."""
    value = os.path.expanduser(value)
    path = Path(base) / value
    if not path.is_dir():
        parts = value.replace("\\", "/").split("/")
        for i in range(len(parts) - 1, -1, -1):
            if parts[i] == "doors" and ".." not in parts[i:]:
                moved = Path(base).joinpath(*parts[i:])
                if moved.is_dir():
                    return moved.resolve()
                break
    return path.resolve()


_DOSBOX_PLACES = ("/Applications/dosbox-x.app/Contents/MacOS/dosbox-x", r"C:\DOSBox-X\dosbox-x.exe")


def find_dosbox(configured: str = "") -> str:
    """Pfad zu DOSBox-X: eingetragen, im PATH oder am üblichen Ort."""
    if configured.strip():
        return os.path.expanduser(configured.strip())
    found = shutil.which("dosbox-x") or next((p for p in _DOSBOX_PLACES if os.path.isfile(p)), None)
    return found or "dosbox-x"


def kill_stale_dos(tmp_dir: Path) -> int:
    """DOSBox-Prozesse beenden, die von einem früheren Lauf dieser Instanz übrig sind (nur macOS/Linux).

    Erkannt werden sie am Aufruf mit `-conf <instanz>/tmp/door-…`; ein anderes DOSBox auf dem Rechner bleibt unberührt.
    """
    if os.name == "nt":
        return 0
    mark = "-conf " + str(tmp_dir.resolve() / "door-")
    try:
        listing = subprocess.run(["ps", "-ax", "-ww", "-o", "pid=", "-o", "command="], capture_output=True,
                                 text=True, errors="replace", timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return 0
    killed = 0
    for line in listing.splitlines():
        pid, _, command = line.strip().partition(" ")
        if mark in command and pid.isdigit() and int(pid) != os.getpid():
            try:
                os.kill(int(pid), signal.SIGKILL)
                killed += 1
            except OSError:                               # schon beendet oder gehört einem anderen Benutzer
                pass
    return killed


def dos_setup(s, door: Dict[str, Any], folder: Path, minutes: int, port: int):
    """Dropfiles in den Spielordner und die DOSBox-Konfiguration schreiben. Gibt (argv, Dropfile-Ordner) zurück."""
    game = game_dir(str(door["dos_dir"]), s.server.base_dir)
    if not game.is_dir() or any(c in str(game) for c in '"\r\n'):
        raise ValueError("Spielordner nicht gefunden: %s" % game)
    drop = game / ("NODE%d" % s.node)
    drop.mkdir(exist_ok=True)
    write_dropfiles(s, door, drop, minutes, "C:\\NODE%d\\" % s.node)
    (drop / "DOOR.JSON").unlink()
    u = s.user
    first, _, last = s.server.config.sysop_name.partition(" ")
    ufirst, _, ulast = u["handle"].partition(" ")
    lines = [s.server.config.bbs_name, first, last, "COM1", "57600 BAUD,N,8,1", "0", ufirst, ulast, u["location"] or "",
             "1" if s.term.ansi else "0", str(u["level"]), str(minutes), "-1"]
    (drop / "DORINFO1.DEF").write_bytes(("\r\n".join(lines) + "\r\n").encode("cp437", "replace"))
    values = {"node": str(s.node), "drop": "C:\\NODE%d" % s.node}
    start = [_expand(x, values) for x in str(door["dos_command"]).splitlines() if x.strip()]
    conf = folder.resolve() / "dosbox.conf"               # voller Pfad: daran erkennt `kill_stale_dos` die eigenen
    conf.write_text("\n".join(["[sdl]", "output=surface", "[serial]",
                               "serial1=nullmodem server:127.0.0.1 port:%d transparent:1" % port,
                               "[autoexec]", "@echo off", 'mount c "%s"' % game, "c:"] + start + ["exit", ""]),
                    encoding="utf-8")
    return [find_dosbox(str(door.get("dosbox") or "")), "-conf", str(conf), "-fastlaunch", "-nomenu", "-exit"], drop


def chain_txt(sess, folder: str, minutes_left: int) -> List[str]:
    """CHAIN.TXT im WWIV-Aufbau (32 Zeilen) für ältere Doors."""
    cfg, u = sess.server.config, sess.user
    now = time.localtime()
    age = ""
    try:
        y, m, d = (int(x) for x in str(u.get("birthdate") or "").split("-"))
        age = str(now.tm_year - y - ((now.tm_mon, now.tm_mday) < (m, d)))
    except ValueError:
        pass
    sysop, level = u["level"] >= 200, u["level"]
    return [str(u["id"]), u["handle"], u["real_name"] or u["handle"], "", age or "0",
            str(u.get("gender") or "U")[:1].upper(), "0.00",
            time.strftime("%m/%d/%y", time.localtime(u["last_login"] or time.time())),
            str(sess.term.width), str(sess.term.height), str(level), "1" if sysop else "0", "1" if sysop else "0",
            "1" if sess.term.ansi else "0", "1", "%d.00" % (minutes_left * 60), folder, folder, "BBS.LOG", "57600",
            "1", cfg.bbs_name, cfg.sysop_name, str(now.tm_hour * 3600 + now.tm_min * 60 + now.tm_sec), "0",
            str(u.get("up_bytes", 0) // 1024), str(u.get("up_files", 0)),
            str(u.get("dl_total", 0) // 1024), str(u.get("dl_files", 0)), "8N1", "57600", str(sess.node)]


def write_dropfiles(sess, door: Dict[str, Any], folder: Path, minutes_left: int,
                    seen_as: str = "", handle: int = 0) -> Dict[str, Path]:
    """DOOR.SYS (52 Zeilen), DOOR32.SYS, CHAIN.TXT und DOOR.JSON schreiben.

    `seen_as`: unter welchem Pfad das Programm den Ordner sieht (DOS); leer = der wirkliche."""
    cfg, u = sess.server.config, sess.user
    name = u["handle"]
    first, _, last = (u["real_name"] or name).partition(" ")
    graphics = "GR" if sess.term.ansi else "NG"
    door_sys = [
        "COM1:", "57600", "8", str(sess.node), "57600", "Y", "Y", "Y", "Y", name, u["location"] or "",
        "000-000-0000", "000-000-0000", "", str(u["level"]), str(u["call_count"]),
        time.strftime("%m/%d/%y", time.localtime(u["last_login"] or time.time())),
        str(minutes_left * 60), str(minutes_left), graphics, str(sess.term.height), "N", "", "",
        str(u["id"]), "01/01/99", "0", "0", "0", "0", "0", "", "", "", "", "", "", "",
        time.strftime("%H:%M"), "", "", str(sess.term.height), "", "", "", "", "", "", "", "", "", "", "", "", "",
    ]
    door_sys = (door_sys + [""] * 52)[:52]
    door32 = ["2", str(handle), "57600", cfg.bbs_name, str(u["id"]), u["real_name"] or name, name, str(u["level"]),
              str(minutes_left), "1" if sess.term.ansi else "0", str(sess.node)]
    files = {
        "DOOR.SYS": "\r\n".join(door_sys) + "\r\n",
        "DOOR32.SYS": "\r\n".join(door32) + "\r\n",
        "CHAIN.TXT": "\r\n".join(chain_txt(sess, seen_as or str(folder) + os.sep, minutes_left)) + "\r\n",
        "DOOR.JSON": json.dumps({
            "bbs": cfg.bbs_name, "node": sess.node, "handle": name, "real_name": u["real_name"],
            "level": u["level"], "user_id": u["id"], "minutes_left": minutes_left, "lang": sess.lang,
            "ansi": sess.term.ansi, "width": sess.term.width, "height": sess.term.height,
            "encoding": sess.term.mode, "door": door["key"]}, ensure_ascii=False),
    }
    out = {}
    for fname, text in files.items():
        p = folder / fname
        p.write_text(text, encoding="cp437", errors="replace")
        out[fname] = p
    return out


def _env(sess, folder: Path) -> Dict[str, str]:
    pkg_parent = str(Path(__file__).resolve().parent.parent)        # damit "-m phosphor.doors_examples..." auch ohne pip-Installation geht
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONPATH": pkg_parent, "TERM": "ansi" if sess.term.ansi else "dumb",
           "LANG": "C.UTF-8" if sess.term.mode == "utf8" else "C",
           "PHOSPHOR_NODE": str(sess.node), "PHOSPHOR_USER": sess.user["handle"],
           "PHOSPHOR_DIR": str(folder), "PHOSPHOR_LANG": sess.lang,
           "COLUMNS": str(sess.term.width), "LINES": str(sess.term.height)}
    if os.name == "nt":
        env["SystemRoot"] = os.environ.get("SystemRoot", "")
    return env


def _expand(arg: str, values: Dict[str, str]) -> str:
    for k, v in values.items():
        arg = arg.replace("{%s}" % k, v)
    return arg


class _Transcoder:
    """Wandelt die Ausgabe des Programms in den Zeichensatz des Anrufers um (zustandsbehaftet)."""

    def __init__(self, door_enc: str, user_mode: str):
        self.dec = codecs.getincrementaldecoder("cp437" if door_enc == "cp437" else "utf-8")(errors="replace")
        self.target = {"utf8": "utf-8", "cp437": "cp437"}.get(user_mode, "ascii")
        self.passthrough = (door_enc == "cp437" and user_mode == "cp437")

    def __call__(self, data: bytes) -> bytes:
        if self.passthrough:
            return data
        text = self.dec.decode(data)
        return text.encode(self.target, errors="replace")


def socket_keys(data: bytes) -> bytes:
    """Eingabe für Socket-Doors: Hinter jedem CR steht wie bei Telnet ein zweites Zeichen.

    OpenDoors-Programme (zum Beispiel uMRC) verarbeiten ein einzelnes CR erst, wenn das nächste Byte da ist. Die BBS
    nimmt das NUL hinter CR beim Lesen weg (und SSH schickt gar keins), deshalb kommt es hier wieder dazu."""
    return re.sub(rb"\r(?![\n\x00])", b"\r\x00", data)


async def run_door(s, door: Dict[str, Any]) -> int:
    if not door.get("single"):
        code = await _run_door(s, door)
        points.award(s.server, s.user["id"], "door")
        return code
    busy = s.server.__dict__.setdefault("busy_doors", set())
    key = str(door["key"]).upper()
    if key in busy:
        await s.say("door.busy")
        return -1
    busy.add(key)
    try:
        code = await _run_door(s, door)
        points.award(s.server, s.user["id"], "door")
        return code
    finally:
        busy.discard(key)


async def _run_door(s, door: Dict[str, Any]) -> int:
    server = s.server
    folder = server.tmp_dir / ("door-%d-%d" % (s.node, int(time.time())))
    folder.mkdir(parents=True, exist_ok=True)
    minutes = s.time_left()
    minutes = 999 if minutes is None else max(1, minutes // 60)
    cap = int(door.get("max_minutes") or 0)
    if cap:
        minutes = min(minutes, cap)
    if door.get("type") == "rlogin":                  # kein Programm, keine Dropfiles: nur weiterreichen
        folder.rmdir()
        code = await rlogin.run(s, door, time.time() + minutes * 60,
                                _Transcoder(str(door.get("encoding", "cp437")).lower(), s.term.mode), _closing)
        if code < 0:
            await s.say("door.fail")
        return code
    # `"socket": true`: Das Programm bekommt statt Pipes ein Socket-Handle (wie Mystic, DOOR32.SYS Zeile 2). Nur macOS/Linux.
    pair = None
    if door.get("socket") and os.name != "nt" and door.get("type") != "dos":
        pair = socket.socketpair()
        pair[1].set_inheritable(True)
    handle = pair[1].fileno() if pair else 0
    files = write_dropfiles(s, door, folder, minutes, handle=handle)
    values = {"socket": str(handle), "python": sys.executable, "node": str(s.node), "handle": s.user["handle"], "dir": str(folder),
              "dropfile": str(files["DOOR.SYS"]), "door32": str(files["DOOR32.SYS"]), "chain": str(files["CHAIN.TXT"])}
    dos = door.get("type") == "dos"
    argv = [] if dos else [_expand(a, values) for a in door["command"]]
    cwd = Path(_expand(str(door.get("cwd") or ""), values) or folder)
    use_pty = bool(door.get("pty")) and _pty is not None and not dos
    transcode = _Transcoder(str(door.get("encoding", "cp437" if dos else "utf8")).lower(), s.term.mode)
    deadline = time.time() + minutes * 60
    stream = s.stream
    code = -1
    master = None
    bridge = drop = None
    sock_reader = sock_writer = None
    modem = asyncio.get_running_loop().create_future()            # DOS: (reader, writer) der COM1-Verbindung

    def _connected(reader, writer) -> None:
        if modem.done():
            writer.close()                                        # nur DOSBox selbst, keine zweite Verbindung
        else:
            modem.set_result((reader, writer))

    try:
        if dos:
            bridge = await asyncio.start_server(_connected, "127.0.0.1", 0)
            argv, drop = dos_setup(s, door, folder, minutes, bridge.sockets[0].getsockname()[1])
            env = _env(s, folder)
            env["HOME"] = os.environ.get("HOME", str(folder))
            if door.get("window"):
                env.update({k: os.environ[k] for k in ("DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR") if k in os.environ})
            else:
                env.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
            proc = await asyncio.create_subprocess_exec(
                *argv, cwd=str(folder), env=env, stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        elif use_pty:
            master, slave = _pty.openpty()
            try:
                import fcntl, struct, termios
                fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", s.term.height, s.term.width, 0, 0))
            except Exception:
                pass
            proc = await asyncio.create_subprocess_exec(
                *argv, cwd=str(cwd), env=_env(s, folder), stdin=slave, stdout=slave, stderr=slave,
                start_new_session=True)
            os.close(slave)
        elif pair:
            proc = await asyncio.create_subprocess_exec(
                *argv, cwd=str(cwd), env=_env(s, folder), stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL, pass_fds=(handle,))
            pair[1].close()                                       # das Programm hat sein Ende; unseres bleibt
            sock_reader, sock_writer = await asyncio.open_connection(sock=pair[0])
        else:
            proc = await asyncio.create_subprocess_exec(
                *argv, cwd=str(cwd), env=_env(s, folder), stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    except (OSError, ValueError) as exc:
        log.error("Door %s konnte nicht starten: %s", door["key"], exc)
        for end in pair or ():
            end.close()
        if bridge:
            bridge.close()
        if drop:
            shutil.rmtree(drop, ignore_errors=True)
        shutil.rmtree(folder, ignore_errors=True)
        await s.say("door.fail")
        return -1
    server.audit("door %s started by %s on node %d" % (door["key"], s.user["handle"], s.node))
    loop = asyncio.get_running_loop()

    async def read_program() -> bytes:
        if dos:
            reader, _writer = await asyncio.shield(modem)
            try:
                return await reader.read(4096)
            except ConnectionError:
                return b""
        if sock_reader is not None:
            try:
                return await sock_reader.read(4096)
            except ConnectionError:
                return b""
        if master is None:
            return await proc.stdout.read(4096)
        fut = loop.create_future()
        loop.add_reader(master, lambda: fut.done() or fut.set_result(None))
        try:
            await fut
        finally:
            loop.remove_reader(master)
        try:
            return os.read(master, 4096)
        except OSError:                               # Linux: EIO, wenn das Programm beendet ist
            return b""

    async def pump_out() -> None:
        while True:
            data = await read_program()
            if not data:
                return
            await stream.write_raw(transcode(data))

    echo = door.get("echo", master is None)          # Pipe-Programme haben kein Terminal, das für sie mitschreibt

    async def pump_in() -> None:
        prev_cr = False
        while True:
            data = await stream.read_raw_some(1024, 1.0)
            if not data:
                continue
            if master is not None:
                os.write(master, data)
                continue
            if sock_writer is not None:                           # Socket: roh weitergeben, das Programm erwartet CR
                try:
                    sock_writer.write(socket_keys(data))
                    await sock_writer.drain()
                except (BrokenPipeError, ConnectionError):
                    return
                continue
            if dos:
                if modem.done():                              # roh weitergeben, DOS erwartet CR
                    modem.result()[1].write(data)
                continue
            lines = bytearray()                       # Pipe: Enter (CR) wird zu LF, Rest unverändert
            shown = bytearray()
            for b in data:
                if b == 10 and prev_cr:
                    prev_cr = False
                    continue
                prev_cr = b == 13
                if b in (13, 10):
                    lines.append(10)
                    shown += b"\r\n"
                elif b in (8, 127) and echo:
                    lines.append(8)
                    shown += b"\b \b"
                else:
                    lines.append(b)
                    if 32 <= b < 127:
                        shown.append(b)
            if echo and shown:
                await stream.write_raw(bytes(shown))
            try:
                proc.stdin.write(bytes(lines))
                await proc.stdin.drain()
            except (BrokenPipeError, ConnectionError):
                return

    out_task = asyncio.ensure_future(pump_out())
    in_task = asyncio.ensure_future(pump_in())
    s.activity = "door:" + door["key"]
    wait_task = asyncio.ensure_future(proc.wait())
    try:
        while True:
            done, _ = await asyncio.wait({wait_task, out_task, in_task}, timeout=1.0,
                                         return_when=asyncio.FIRST_COMPLETED)
            if in_task in done and in_task.exception():
                raise in_task.exception()
            if proc.returncode is not None:
                try:
                    await asyncio.wait_for(out_task, 3.0)       # Rest der Ausgabe noch zustellen
                except (asyncio.TimeoutError, asyncio.CancelledError):
                    pass
                break
            if time.time() >= deadline or _closing(s):
                break
        code = proc.returncode if proc.returncode is not None else -1
    finally:
        in_task.cancel()
        out_task.cancel()
        wait_task.cancel()
        # Abgebrochene Aufgaben zu Ende laufen lassen, damit sie den Lesezugriff auf den Anrufer freigeben
        await asyncio.gather(in_task, out_task, wait_task, return_exceptions=True)
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await proc.wait()
        if sock_writer is not None:
            sock_writer.close()
        if bridge:
            bridge.close()
            if modem.done() and not modem.cancelled():
                modem.result()[1].close()
        if drop:
            shutil.rmtree(drop, ignore_errors=True)
        if master is not None:
            try:
                os.close(master)
            except OSError:
                pass
        shutil.rmtree(folder, ignore_errors=True)
        s.activity = "menu"
        try:
            await stream.purge_raw()
        except Exception:
            pass
    return code


def _closing(s) -> bool:
    check = getattr(s.stream.writer, "is_closing", None)
    return bool(check and check())


def listed_doors(s) -> List[Dict[str, Any]]:
    """Die Spiele, die diesem Anrufer im Menü angezeigt werden: nicht ausgeblendet, Stufe und Gruppen erfüllt."""
    return [d for d in load_doors(s.server.base_dir)
            if not d.get("hidden") and s.level >= int(d.get("level", 0)) and _door_groups_ok(s, d)]


def _door_groups_ok(s, door: dict) -> bool:
    """Hat ein Door `"groups": [...]`, müssen Benutzer Mitglied einer dieser Gruppen sein (Stufe 200+ immer)."""
    if door.get("acs") and not s.server.db.acs_ok(str(door["acs"]), s.user["id"], s.level):
        return False
    wanted = {str(g).lower() for g in door.get("groups", [])}
    if not wanted or s.level >= 200:
        return True
    return any(g["name"].lower() in wanted for g in s.server.db.user_groups(s.user["id"]))


DOOR_ART_ROWS, DOOR_ART_COLUMNS = 5, (4, 42)         # Plätze, die das Bild `doors_menu` für die Liste frei lässt


def _door_entry(n: int, door: Dict[str, Any], selected: bool, color: str = "|17|15") -> str:
    """Ein Spiel an seinem Platz im Bild, mit Balken oder ohne."""
    column, row = divmod(n, DOOR_ART_ROWS)
    key, name = esc(str(door["key"]).upper()), esc(str(door["name"])[:30])
    text = "%s[%s] %s|16|07" % (color, key, name) if selected else "|12[%s] |07%s" % (key, name)
    return "\x1b[%d;%dH%s" % (5 + row, DOOR_ART_COLUMNS[column], text)


async def _door_screen(s, doors: List[Dict[str, Any]], sel: int = -1) -> bool:
    """Die Spieleliste in das Bild `doors_menu` des Themes schreiben, falls es eins gibt und alles hineinpasst."""
    if not s.term.ansi or s.term.height < 24 or s.term.columns < 80 or len(doors) > DOOR_ART_ROWS * 2:
        return False
    art = s.theme.screen("doors_menu", s.lang, s.term.columns)
    if art is None:
        return False
    art = art.rstrip("\n")
    if art.count("\n") + 1 >= s.term.height:                # keine freie Zeile für die Eingabe: lieber die Liste zeigen
        return False
    out = ["|CL", art]
    out += [_door_entry(n, d, n == sel, barcolor.bar(s)) for n, d in enumerate(doors)]
    prompt, _home = _art_prompt(s)
    await s.term.send("".join(out) + prompt)
    return True


def _art_prompt(s) -> Tuple[str, str]:
    """Eingabezeile in der letzten Bildschirmzeile, ohne Zeilenumbruch. Ein Umbruch dort würde das ganze Bild um eine
    Zeile hochschieben, und die festen Koordinaten der Spiele stimmten nicht mehr. Gibt (Zeile zeichnen, Schreibmarke)."""
    text = s.t("doors.prompt").lstrip("\n")
    row = s.term.height
    col = min(s.term.columns, len(re.sub(r"\|\d\d", "", text)) + 1)
    return s.term.goto(1, row) + "\x1b[K" + text, s.term.goto(col, row)


async def _art_key(s, doors: List[Dict[str, Any]], sel: int):
    """Taste im Spielebild lesen; Pfeile bewegen den Balken, Enter wählt das markierte Spiel. Gibt (Taste, Platz)."""
    while True:
        key = await s.term.read_key()
        step = {"UP": -1, "DOWN": 1, "LEFT": -DOOR_ART_ROWS, "RIGHT": DOOR_ART_ROWS}.get(key)
        if step is None or not choice.enabled(s):
            if key == "ENTER" and choice.enabled(s):
                key = str(doors[sel]["key"])
            return key, sel
        new = (sel + step) % len(doors) if abs(step) == 1 else sel + step
        if 0 <= new < len(doors):
            await s.term.send(_door_entry(sel, doors[sel], False) + _door_entry(new, doors[new], True, barcolor.bar(s))
                              + _art_prompt(s)[1])
            sel = new


@action("door")
async def door_direct(s, arg: str) -> None:
    """Ein bestimmtes Door direkt starten (`door:KENNUNG`); ohne Kennung die Liste. Stufe und Gruppen gelten wie in der Liste;
    ein ausgeblendetes Door (`hidden`) lässt sich auf diesem Weg trotzdem starten."""
    key = arg.strip().upper()
    if not key:
        return await doors_menu(s, "")
    # Auch ausgeblendete Doors ("hidden") lassen sich so aus einem Menü starten; Stufe und Gruppen gelten weiterhin.
    door = next((d for d in load_doors(s.server.base_dir) if str(d["key"]).upper() == key
                 and s.level >= int(d.get("level", 0)) and _door_groups_ok(s, d)), None)
    if door is None:
        await s.say("doors.none")
        return await s.pause()
    await s.enforce_limits()
    code = await run_door(s, door)
    await s.term.send("|07\n")
    if code not in (0, -1):
        await s.say("door.exit", code=code)
    await s.pause()


@action("doors")
async def doors_menu(s, arg: str) -> None:
    if "doors" in s.theme.menus():                      # die Spieleliste ist ein Menü (Menü-Werkstatt): Bild, Tasten, Farben dort
        return await run_menu(s, "doors")
    doors = listed_doors(s)
    sel = 0
    while True:
        bar = choice.enabled(s)
        drawn = bool(doors) and await _door_screen(s, doors, sel if bar else -1)
        if not drawn:
            await s.head("head_doors", "doors.title", clear=True)
        if not doors:
            await s.say("doors.none")
            await s.pause()
            return
        if drawn:
            key, sel = await _art_key(s, doors, sel)
        else:
            block = "".join("  |14[%s]|07 %s\n" % (esc(str(d["key"]).upper()), esc(str(d["name"]))) for d in doors)
            key = await choice.ask(s, block + s.t("doors.prompt.bar" if bar else "doors.prompt"),
                                   default=str(doors[sel]["key"]), vertical=True)
        await s.term.send("|07\n")
        if key in ("ESC", "ENTER", "q", "Q"):
            return
        door = next((d for d in doors if str(d["key"]).upper() == key.upper()), None)
        if door is None:
            continue
        sel = doors.index(door)
        await s.enforce_limits()
        code = await run_door(s, door)
        await s.term.send("|07\n")
        if code not in (0, -1):
            await s.say("door.exit", code=code)
        await s.pause()
