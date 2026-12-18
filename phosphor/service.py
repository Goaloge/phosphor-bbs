"""Die BBS als systemd-Dienst (Linux, Raspberry Pi): erkennen und mit `sudo -n systemctl` steuern.

Der Einrichtungsassistent legt den Dienst `phosphor-bbs` an und auf Wunsch eine sudo-Regel, die genau drei Befehle ohne
Passwort erlaubt (start, stop, restart des Dienstes). Mehr darf die Steuer-Oberfläche damit nicht.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional, Tuple

SERVICE = "phosphor-bbs"
UNIT = Path("/etc/systemd/system/%s.service" % SERVICE)
SUDOERS = Path("/etc/sudoers.d/%s" % SERVICE)
ACTIONS = ("start", "stop", "restart")


def systemctl() -> Optional[str]:
    """Voller Pfad von systemctl; die sudo-Regel muss genau diesen Pfad nennen."""
    found = shutil.which("systemctl") if sys.platform.startswith("linux") else None
    return os.path.realpath(found) if found else None


def manages(base: Path) -> bool:
    """Gehört der Dienst zu dieser Instanz? Dann steht ihr Ordner in der ExecStart-Zeile."""
    if not systemctl():
        return False
    try:
        text = UNIT.read_text(encoding="utf-8")
    except OSError:
        return False
    wanted = " --dir %s" % Path(base).resolve()
    return any(line.startswith("ExecStart=") and (line.rstrip() + " ").find(wanted + " ") >= 0 for line in text.splitlines())


def main_pid() -> int:
    ctl = systemctl()
    if not ctl:
        return 0
    try:
        out = subprocess.run([ctl, "show", "-p", "MainPID", "--value", SERVICE], capture_output=True, text=True,
                             timeout=5).stdout.strip()
        return int(out or 0)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 0


def sudoers_text(user: str) -> str:
    ctl = systemctl() or "/usr/bin/systemctl"
    rules = ", ".join("%s %s %s" % (ctl, action, SERVICE) for action in ACTIONS)
    return ("# Phosphor BBS: die Steuer-Oberfläche darf den Dienst starten, stoppen und neu starten, sonst nichts.\n"
            "%s ALL=(root) NOPASSWD: %s\n" % (user, rules))


def control(action: str) -> Tuple[bool, str]:
    """`sudo -n systemctl <aktion> phosphor-bbs`; ohne sudo-Regel schlägt es sofort fehl, ohne nach einem Passwort zu fragen."""
    if action not in ACTIONS or not systemctl():
        return False, "Dienststeuerung nicht verfügbar."
    try:
        done = subprocess.run(["sudo", "-n", systemctl(), action, SERVICE], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    if done.returncode == 0:
        return True, ""
    return False, ("Die BBS läuft als Dienst, und die Oberfläche darf ihn nicht steuern. Einmal `phosphor setup` ausführen "
                   "und die Frage zur sudo-Regel mit j beantworten, oder im Terminal: sudo systemctl %s %s" % (action, SERVICE))
