"""Prüft, welche Zusatzprogramme und Python-Pakete vorhanden sind, und sagt bei fehlenden, wie man sie installiert.

Gebraucht wird: Zmodem (lrzsz), Entpacker (7-Zip), DOSBox-X für DOS-Doors, asyncssh für den SSH-Zugang, openssl für
TLS-Zertifikate, pywebview für das App-Fenster. Alles ist **optional**; „gebraucht“ heißt nur: die aktuelle
Konfiguration setzt es voraus (zum Beispiel ein SSH-Port oder eine DOS-Door). Es wird nie etwas installiert, nur
angezeigt, wie."""
from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import archives, doors, xfer
from .config import Config

SYSTEMS = ("linux", "mac", "windows")


def current_system() -> str:
    return "mac" if sys.platform == "darwin" else "windows" if sys.platform.startswith("win") else "linux"


def _pip(package: str, system: str) -> str:
    return ("py -m pip install --user %s" if system == "windows" else "python3 -m pip install --user %s") % package


def _apt_or(apt_name: str, other: str = "") -> Callable[[str], str]:
    """Installationsbefehl je System: auf Linux apt (wenn vorhanden), sonst der Hinweis `other`."""
    def how(system: str) -> str:
        if system != "linux":
            return other
        return "sudo apt install %s" % apt_name if shutil.which("apt-get") else "Paket „%s“ über den Paketmanager deiner Distribution installieren" % apt_name
    return how


def _find_py(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def _dos_doors(base: Path) -> bool:
    path = Path(base) / "config" / "doors.json"
    try:
        return any(isinstance(d, dict) and d.get("type") == "dos" and not d.get("hidden") for d in json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return False


def _dosbox(cfg: Config) -> Optional[str]:
    path = doors.find_dosbox()
    return path if shutil.which(path) or Path(path).is_file() else None


def check(base: Path, cfg: Config, system: Optional[str] = None) -> List[Dict[str, Any]]:
    """Eine Zeile je Programm: id, name, what, state (ok, missing, optional), detail, how (je System) und `install` für dieses System."""
    system = system or current_system()
    items: List[Dict[str, Any]] = []

    def add(id: str, name: str, what: str, found: Optional[str], needed: bool, how: Dict[str, str], detail_missing: str = "") -> None:
        state = "ok" if found else ("missing" if needed else "optional")
        items.append({"id": id, "name": name, "what": what, "state": state,
                      "detail": found or detail_missing, "needed": needed,
                      "how": {s: how.get(s, "") for s in SYSTEMS}, "install": how.get(system, "")})

    sz, rz = xfer.find_zmodem()
    apt_lrzsz = _apt_or("lrzsz")
    add("zmodem", "Zmodem (lrzsz)", "Schnelle Datei-Übertragung mit Wiederaufnahme für Terminalprogramme wie SyncTERM. Ohne gehen Ymodem und Xmodem.",
        "%s, %s" % (sz, rz) if sz and rz else None, False,
        {"linux": apt_lrzsz("linux"), "mac": "brew install lrzsz",
         "windows": "Unter Windows nicht verfügbar. Die BBS bietet dort Ymodem und Xmodem."})

    lacking = archives.missing(cfg.archivers)
    seven = next((p for p in map(archives.find_program, ("7zz", "7z")) if p), None)
    add("packer", "Entpacker (7-Zip)", "Entpackt 7z, ARJ, LHA/LZH, RAR und CAB bei Uploads, um Beschreibungen zu lesen. ZIP und TAR sind eingebaut.",
        seven if not lacking else None, False,
        {"linux": _apt_or("7zip")("linux") + ("  (ältere Systeme: p7zip-full)" if shutil.which("apt-get") else ""),
         "mac": "brew install sevenzip", "windows": "winget install 7zip.7zip"},
        detail_missing=("fehlt für: %s" % ", ".join(n.upper() for n in lacking)) if lacking else "")

    dos_needed = _dos_doors(base)
    add("dosbox", "DOSBox-X", "Startet DOS-Doors wie LORD II, Kiosk oder Hackarama.", _dosbox(cfg), dos_needed,
        {"linux": _apt_or("dosbox-x")("linux"), "mac": "brew install --cask dosbox-x", "windows": "winget install joncampbell123.DOSBox-X"},
        detail_missing="wird von DOS-Doors gebraucht" if dos_needed else "")

    ssh_needed = bool(cfg.ssh_port)
    add("asyncssh", "asyncssh (Python)", "SSH-Zugang für Anrufer.", "installiert" if _find_py("asyncssh") else None, ssh_needed,
        {"linux": ("sudo apt install python3-asyncssh" if shutil.which("apt-get") else _pip("asyncssh", "linux")),
         "mac": _pip("asyncssh", "mac"), "windows": _pip("asyncssh", "windows")},
        detail_missing="der SSH-Port ist eingestellt" if ssh_needed else "")

    tls_needed = bool(cfg.tls_port or cfg.web_tls or cfg.nntp_tls)
    ossl = shutil.which("openssl")
    add("openssl", "openssl", "Erzeugt TLS-Zertifikate für Telnet und Web über TLS.", ossl, tls_needed,
        {"linux": _apt_or("openssl")("linux"), "mac": "brew install openssl", "windows": "winget install ShiningLight.OpenSSL.Light"},
        detail_missing="TLS ist eingeschaltet" if tls_needed else "")

    if system != "mac":                                           # die Mac-App bringt ihr Fenster selbst mit
        add("webview", "pywebview (Python)", "Eigenes Fenster für die Steuer-Oberfläche statt Browser.",
            "installiert" if _find_py("webview") else None, False,
            {"linux": ("sudo apt install python3-webview" if shutil.which("apt-get") else _pip("pywebview", "linux")),
             "windows": _pip("pywebview", "windows")})
    return items
