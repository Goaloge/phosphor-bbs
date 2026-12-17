"""Die Steuer-Oberfläche als eigene App (Fenster statt Browser).

- macOS: `Phosphor.app` (Swift, Fenster mit Webansicht), gebaut von `tools/build_mac_app.sh`.
- Windows und Linux: ein Fenster über das Python-Paket `pywebview` (`pip install pywebview`; unter Linux zusätzlich GTK oder Qt).
- Ist beides nicht möglich, öffnet sich die Oberfläche wie bisher im Browser, mit einem Hinweis.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAC_APP = ROOT / "Phosphor.app"
BUILD = ROOT / "tools" / "build_mac_app.sh"


def _browser(base: Path, port: int, why: str) -> int:
    from . import gui
    print(why, flush=True)
    return gui.serve(base, port, True)


def run_mac(base: Path, port: int) -> int:
    if not (MAC_APP / "Contents" / "MacOS" / "Phosphor").exists():
        if not BUILD.exists() or not shutil.which("swiftc"):
            return _browser(base, port, "Die Mac-App fehlt und lässt sich ohne den Swift-Compiler (Xcode oder `xcode-select --install`) "
                                        "nicht bauen. Die Oberfläche öffnet sich stattdessen im Browser.")
        print("Die Mac-App „Phosphor.app“ wird gebaut (einmalig, rund eine Minute) …", flush=True)
        if subprocess.run([str(BUILD)], cwd=str(ROOT)).returncode != 0 or not MAC_APP.exists():
            return _browser(base, port, "Das Bauen der App ist fehlgeschlagen. Die Oberfläche öffnet sich stattdessen im Browser.")
    # `open` reicht die Argumente nur an eine neu gestartete App weiter; eine schon laufende App wird nach vorn geholt
    subprocess.run(["open", str(MAC_APP), "--args", "--dir", str(base)])
    return 0


def run_webview(base: Path, port: int) -> int:
    try:
        import webview                                      # type: ignore
    except ImportError:
        return _browser(base, port, "Für ein eigenes Fenster fehlt das Paket pywebview (pip install pywebview). "
                                    "Die Oberfläche öffnet sich stattdessen im Browser.")
    from . import gui
    httpd, _state, url = gui.make_server(base, port)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        webview.create_window("Phosphor BBS – Steuerung", url, width=1220, height=800, min_size=(520, 420))
        webview.start()
    finally:
        httpd.shutdown()
        httpd.server_close()
    return 0


def run(base: Path, port: int = 0) -> int:
    base = Path(base).resolve()
    return run_mac(base, port) if sys.platform == "darwin" else run_webview(base, port)
