"""Einrichtungsassistent: `python -m phosphor setup`.

Legt die Instanz an (bei Bedarf), bietet Zusatzpakete an, setzt eine Verknüpfung „Phosphor BBS“ auf den Desktop bzw.
ins Startmenü und richtet unter Linux auf Wunsch den Start beim Hochfahren ein. Es wird nichts ohne Rückfrage
installiert. Passwörter gibst du nur selbst im Terminal ein.
"""
from __future__ import annotations

import argparse
import getpass
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from . import service

ROOT = Path(__file__).resolve().parent.parent          # Ordner, aus dem `python -m phosphor` läuft (Archiv oder Paketverzeichnis)
SERVICE = service.SERVICE


def ask(question: str, default: bool = False) -> bool:
    try:
        answer = input("%s (%s) " % (question, "J/n" if default else "j/N")).strip().lower()
    except EOFError:
        return default
    return default if not answer else answer[0] in "jy"


def default_dir() -> Path:
    return Path.home() / "bbs"


def python_command() -> str:
    """Der Python-Aufruf für Verknüpfungen; unter Windows ohne Konsolenfenster (pythonw)."""
    exe = Path(sys.executable)
    if os.name == "nt" and (exe.with_name("pythonw.exe")).exists():
        return str(exe.with_name("pythonw.exe"))
    return str(exe)


def desktop_entry(base: Path) -> str:
    """Eintrag für Startmenü und Desktop (Linux, Raspberry Pi OS)."""
    return ("[Desktop Entry]\nType=Application\nName=Phosphor BBS\nComment=Steuer-Oberfläche der BBS\n"
            "Path=%s\nExec=\"%s\" -m phosphor app --dir \"%s\"\nTerminal=false\nCategories=Network;\nStartupNotify=true\n"
            % (ROOT, sys.executable, base))


def mac_command(base: Path) -> str:
    return "#!/bin/bash\ncd '%s' || exit 1\nexec '%s' -m phosphor app --dir '%s'\n" % (ROOT, sys.executable, base)


def windows_shortcut_script(link: Path, base: Path) -> str:
    quote = lambda s: str(s).replace("'", "''")
    return ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');$s.TargetPath='%s';"
            "$s.Arguments='-m phosphor app --dir \"%s\"';$s.WorkingDirectory='%s';$s.Description='Phosphor BBS';$s.Save()"
            % (quote(link), quote(python_command()), quote(base), quote(ROOT)))


def create_shortcuts(base: Path, home: Optional[Path] = None) -> List[Path]:
    """Legt je nach System eine Verknüpfung an und gibt die Pfade zurück."""
    home = home or Path.home()
    made: List[Path] = []
    if sys.platform == "darwin":
        target = home / "Desktop" / "Phosphor BBS.command"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(mac_command(base), encoding="utf-8")
        target.chmod(0o755)
        made.append(target)
    elif os.name == "nt":
        folders = [home / "Desktop"]
        appdata = os.environ.get("APPDATA")
        if appdata:
            folders.append(Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
        for folder in folders:
            folder.mkdir(parents=True, exist_ok=True)
            link = folder / "Phosphor BBS.lnk"
            done = subprocess.run(["powershell", "-NoProfile", "-Command", windows_shortcut_script(link, base)],
                                  capture_output=True)
            if done.returncode == 0 and link.exists():
                made.append(link)
    else:
        apps = home / ".local" / "share" / "applications"
        apps.mkdir(parents=True, exist_ok=True)
        entry = apps / "phosphor-bbs.desktop"
        entry.write_text(desktop_entry(base), encoding="utf-8")
        entry.chmod(0o755)
        made.append(entry)
        if (home / "Desktop").is_dir():
            copy = home / "Desktop" / "Phosphor BBS.desktop"
            shutil.copyfile(entry, copy)
            copy.chmod(0o755)
            made.append(copy)
    return made


def service_unit(base: Path, user: str) -> str:
    return ("[Unit]\nDescription=Phosphor BBS\nAfter=network-online.target\nWants=network-online.target\n\n"
            "[Service]\nUser=%s\nWorkingDirectory=%s\nExecStart=%s -m phosphor run --dir %s\nRestart=on-failure\n"
            "RestartSec=5\n\n[Install]\nWantedBy=multi-user.target\n" % (user, ROOT, sys.executable, base))


def install_service(base: Path, restart: bool = False) -> bool:
    """Start beim Hochfahren (systemd). `sudo` fragt selbst nach dem Passwort."""
    if not shutil.which("systemctl") or not shutil.which("sudo"):
        print("   systemd oder sudo fehlt, übersprungen.")
        return False
    unit = service_unit(base, getpass.getuser())
    path = "/etc/systemd/system/%s.service" % SERVICE
    print("   Es wird %s angelegt. sudo fragt nach deinem Passwort." % path)
    for command, data in ((["sudo", "tee", path], unit), (["sudo", "systemctl", "daemon-reload"], None),
                          (["sudo", "systemctl", "enable", "--now", SERVICE], None)) + \
            ((["sudo", "systemctl", "restart", SERVICE], None),) * restart:
        done = subprocess.run(command, input=data, text=True, stdout=subprocess.DEVNULL if data else None)
        if done.returncode != 0:
            print("   Das hat nicht geklappt (%s)." % " ".join(command))
            return False
    print("   Läuft jetzt und startet beim Hochfahren automatisch. Stoppen: sudo systemctl stop %s" % SERVICE)
    return True


def install_sudoers() -> bool:
    """Eine sudo-Regel, die der Steuer-Oberfläche genau start, stop und restart des Dienstes ohne Passwort erlaubt.
    Die Datei wird vor dem Einsetzen mit `visudo -cf` geprüft; sudo fragt selbst nach dem Passwort."""
    import tempfile
    if not service.systemctl() or not shutil.which("sudo") or not shutil.which("visudo"):
        print("   sudo, visudo oder systemd fehlt, übersprungen.")
        return False
    text = service.sudoers_text(getpass.getuser())
    with tempfile.NamedTemporaryFile("w", suffix=".sudoers", delete=False, encoding="utf-8") as tmp:
        tmp.write(text)
        name = tmp.name
    try:
        print("   Es wird %s angelegt:\n   %s" % (service.SUDOERS, text.splitlines()[-1]))
        for command in (["sudo", "visudo", "-cf", name],
                        ["sudo", "install", "-m", "0440", "-o", "root", "-g", "root", name, str(service.SUDOERS)]):
            if subprocess.run(command, stdout=subprocess.DEVNULL).returncode != 0:
                print("   Das hat nicht geklappt (%s). Es wurde nichts verändert." % " ".join(command[:3]))
                return False
    finally:
        os.unlink(name)
    print("   Fertig. Die Steuer-Oberfläche kann die BBS jetzt starten, stoppen und neu starten.")
    return True


def has_display() -> bool:
    """Gibt es eine Oberfläche mit Fenstern? Auf einem Raspberry Pi ohne Bildschirm nicht."""
    return sys.platform != "linux" or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def externally_managed() -> bool:
    """Debian, Raspberry Pi OS und Ubuntu sperren `pip install` für das System (PEP 668)."""
    import sysconfig
    return (Path(sysconfig.get_path("stdlib")) / "EXTERNALLY-MANAGED").exists()


def install_package(module: str, package: str, apt_name: str) -> bool:
    """Ein Paket installieren: über apt, wo pip gesperrt ist, sonst über pip --user."""
    if sys.platform.startswith("linux") and externally_managed() and shutil.which("apt-get") and shutil.which("sudo"):
        print("   Dieses System sperrt pip; Phosphor nimmt apt (sudo fragt nach deinem Passwort).")
        done = subprocess.run(["sudo", "apt-get", "install", "-y", apt_name])
    else:
        done = subprocess.run([sys.executable, "-m", "pip", "install", "--user", package])
    if done.returncode != 0:
        print("   Das hat nicht geklappt, Meldung siehe oben.")
        return False
    return True


def extras() -> bool:
    """Zusatzpakete nach Rückfrage; gibt True zurück, wenn etwas installiert wurde (laufende BBS neu starten)."""
    wanted = [("webview", "pywebview", "python3-webview", "eigenes Fenster für die Steuer-Oberfläche"),
              ("asyncssh", "asyncssh>=2.14", "python3-asyncssh", "SSH-Zugang für Anrufer")]
    if sys.platform == "darwin" or not has_display():
        wanted = wanted[1:]                  # Mac-App bringt ihr Fenster mit; ohne Bildschirm braucht es keins
    changed = False
    for module, package, apt_name, text in wanted:
        try:
            __import__(module)
            print("   %s ist schon da." % package.split(">")[0])
            continue
        except Exception:
            pass
        if ask("   %s installieren (%s)?" % (package.split(">")[0], text)):
            changed = install_package(module, package, apt_name) or changed
    return changed


def run(args) -> int:
    if sys.version_info < (3, 9):
        print("Phosphor BBS braucht Python 3.9 oder neuer.", file=sys.stderr)
        return 1
    print("Phosphor BBS – Einrichtung\n")
    base = Path(args.dir).expanduser() if args.dir else default_dir()
    if not args.dir:
        answer = input("Wohin soll die BBS (Ordner)?  [%s] " % base).strip()
        if answer:
            base = Path(answer).expanduser()
    base = base.resolve()
    print("\n1) BBS anlegen")
    if (base / "config" / "bbs.json").is_file():
        print("   %s ist schon eingerichtet." % base)
    else:
        from .__main__ import cmd_init
        code = cmd_init(argparse.Namespace(dir=str(base), name=None, sysop=None, port=0))
        if code:
            return code
    print("\n2) Zusatzpakete")
    installed = extras()
    print("\n3) Verknüpfung „Phosphor BBS“")
    made = create_shortcuts(base) if ask("   Auf dem Desktop bzw. im Startmenü anlegen?", True) else []
    for path in made:
        print("   %s" % path)
    if sys.platform.startswith("linux"):
        print("\n4) Start beim Hochfahren")
        have = service.manages(base)
        if have:
            print("   Der Dienst %s ist schon eingerichtet." % SERVICE)
            if installed:
                print("   Neu starten, damit die BBS die Zusatzpakete nutzt:  sudo systemctl restart %s" % SERVICE)
        elif ask("   Als Dienst einrichten (empfohlen für den Raspberry Pi)?"):
            have = install_service(base, restart=installed)
        if have and ask("   Der Steuer-Oberfläche erlauben, den Dienst zu starten, zu stoppen und neu zu starten "
                        "(sudo-Regel nur für diese drei Befehle)?", True):
            install_sudoers()
    print("\nFertig. Die Steuer-Oberfläche startest du mit der Verknüpfung „Phosphor BBS“ oder mit:")
    print("   %s -m phosphor app --dir \"%s\"" % (Path(sys.executable).name, base))
    print("Die BBS selbst: %s -m phosphor run --dir \"%s\"" % (Path(sys.executable).name, base))
    return 0


def launch(args) -> int:
    """Menüeintrag „Phosphor BBS“ aus dem Paket: Steuer-Oberfläche der BBS in ~/bbs, beim ersten Mal erst die Einrichtung."""
    base = default_dir()
    if not (base / "config" / "bbs.json").is_file():
        terminal = shutil.which("x-terminal-emulator") or shutil.which("lxterminal") or shutil.which("xterm")
        if not terminal:
            print("Noch keine BBS in %s. Richte sie im Terminal ein:  phosphor setup" % base, file=sys.stderr)
            return 1
        subprocess.run([terminal, "-e", sys.executable, "-m", "phosphor", "setup", "--dir", str(base)])
    from . import app
    return app.run(base, 0)
