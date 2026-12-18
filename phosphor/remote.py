"""Die Steuer-Oberfläche einer BBS auf einem anderen Rechner (Raspberry Pi, Server) lokal öffnen.

`python -m phosphor remote benutzer@adresse` baut eine SSH-Verbindung auf, startet drüben die Oberfläche und leitet sie
über einen Tunnel auf diesen Rechner um. Die Oberfläche selbst bleibt am anderen Rechner auf 127.0.0.1; ins Netz
gestellt wird nichts. Das SSH-Passwort fragt ssh selbst ab.
"""
from __future__ import annotations

import json
import re
import shlex
import socket
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path
from typing import List, Optional

MEMORY = Path.home() / ".phosphor-remote.json"
URL = re.compile(r"http://127\.0\.0\.1:(\d+)/\?t=\S+")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def ssh_command(target: str, remote_dir: str, port: int) -> List[str]:
    """Der ssh-Aufruf: Tunnel plus die Oberfläche auf dem anderen Rechner."""
    remote = "phosphor gui --dir %s --port %d --no-browser" % (shlex.quote(remote_dir) if remote_dir != "~/bbs"
                                                                else "~/bbs", port)
    return ["ssh", "-o", "ExitOnForwardFailure=yes", "-L", "%d:127.0.0.1:%d" % (port, port), target, remote]


def read_target() -> str:
    try:
        saved = json.loads(MEMORY.read_text(encoding="utf-8")).get("target", "")
    except (OSError, ValueError):
        saved = ""
    answer = input("Verbinden mit (benutzer@adresse)%s: " % (" [%s]" % saved if saved else "")).strip()
    return answer or saved


def run(args) -> int:
    target = args.target or read_target()
    if not target or "@" not in target:
        print("Bitte so angeben: benutzer@adresse, zum Beispiel pi@192.168.1.50", file=sys.stderr)
        return 1
    try:
        MEMORY.write_text(json.dumps({"target": target}), encoding="utf-8")
    except OSError:
        pass
    port = args.port or free_port()
    print("Verbinde mit %s (SSH fragt gegebenenfalls nach dem Passwort) …" % target, flush=True)
    try:
        proc = subprocess.Popen(ssh_command(target, args.dir, port), stdout=subprocess.PIPE, text=True)
    except FileNotFoundError:
        print("ssh wurde nicht gefunden. Unter Windows 10/11: Einstellungen, Apps, Optionale Features, OpenSSH-Client.",
              file=sys.stderr)
        return 1
    opened = threading.Event()

    def pump():
        for line in proc.stdout:
            print(line.rstrip(), flush=True)
            found = URL.search(line)
            if found and not opened.is_set():
                opened.set()
                webbrowser.open(found.group(0))
                print("\nDie Oberfläche ist geöffnet. Dieses Fenster offen lassen; Beenden mit Strg-C.", flush=True)
    reader = threading.Thread(target=pump, daemon=True)
    reader.start()
    try:
        code = proc.wait()
        reader.join(2)
        return code
    except KeyboardInterrupt:
        proc.terminate()
        return 0
