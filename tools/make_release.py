#!/usr/bin/env python3
"""Baut die Download-Pakete nach dist/: Archive für Windows, macOS und Linux und ein .deb (Raspberry Pi, Debian, Ubuntu).

Nur Standardbibliothek. Es kommen ausschließlich die unten genannten Dateien hinein, nie Daten einer Instanz."""
from __future__ import annotations

import gzip
import io
import re
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
VERSION = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(), re.M).group(1)
COMMON = ["phosphor", "LICENSE", "README.md", "README.en.md", "KONZEPT.md", "pyproject.toml", "docs", "FILE_ID.DIZ"]
EXTRA = {
    "windows": ["Phosphor installieren.bat", "Phosphor starten.bat", "Phosphor Pi verbinden.bat", "Entpacker installieren.bat"],
    "macos": ["Phosphor installieren.command", "Phosphor starten.command", "Phosphor Pi verbinden.command", "Zusatzpakete installieren.command", "tools/build_mac_app.sh", "tools/mac_app"],
    "linux": ["phosphor-installieren.sh", "phosphor-gui.sh", "phosphor-pi-verbinden.sh", "Zusatzpakete installieren.command"],
}
EXECUTABLE = (".command", ".sh")
PRIVATE = "phosphor/themes/gehirn/"          # bleibt in der eigenen Mailbox


DIZ_BULLETS = [
    "Message + file bases, lightbar, ANSI",
    "FidoNet: BinkP, echo, netmail, TIC,|AreaFix/FileFix, many networks",
    "Doors: native, DOS, socket (MRC chat)",
    "QWK, ZMODEM, web terminal, SSH, panel",
]
# System -> (Untertitel, Zeilen zum Paket); ohne System die allgemeine Fassung im Projektordner
DIZ_SYSTEMS = {
    None: ("Telnet/SSH BBS in pure Python", ["German + English; Win/Mac/Linux/Pi", "Python 3.9+, no extras. MIT license"]),
    "windows": ("Package for WINDOWS", ["German + English. Python 3.9+. MIT", "Start: Phosphor installieren.bat"]),
    "macos": ("Package for macOS", ["German + English. Python 3.9+. MIT", "Start: Phosphor installieren.command"]),
    "linux": ("Package for LINUX", ["German + English. Python 3.9+. MIT", "Start: sh phosphor-installieren.sh"]),
    "debian": ("DEBIAN / UBUNTU / RASPBERRY PI", ["German + English. MIT license", "sudo apt install ./phosphor-bbs*.deb"]),
}
DIZ_WIDTH = 45


def diz(system=None) -> bytes:
    """FILE_ID.DIZ mit der aktuellen Version: 45 Zeichen breit, 14 Zeilen, Rahmen und Blöcke in CP437, Zeilenende CR LF.
    Jedes Paket bekommt seine Fassung (System und Installation), die allgemeine liegt im Hauptordner des Projekts. Keine Steuerzeichen und keine ANSI-Farben: Die Datei soll überall lesbar bleiben."""
    inner = DIZ_WIDTH - 2

    def row(text: str, center: bool = False) -> str:
        if len(text) > inner:
            raise SystemExit("FILE_ID.DIZ: Zeile zu lang: %r" % text)
        return "\u2551" + (text.center(inner) if center else text.ljust(inner)) + "\u2551"

    bar = lambda l, r: l + "\u2550" * inner + r
    lines = [bar("\u2554", "\u2557"),
             row("\u2591\u2592\u2593\u2588 PHOSPHOR BBS v%s \u2588\u2593\u2592\u2591" % VERSION, True),
             row(DIZ_SYSTEMS[system][0], True),
             bar("\u2560", "\u2563")]
    for item in DIZ_BULLETS + DIZ_SYSTEMS[system][1]:
        for n, part in enumerate(item.split("|")):
            lines.append(row((" \u25a0 " if n == 0 else "   ") + part))
    lines += [bar("\u2560", "\u2563"), row("github.com/Goaloge/phosphor-bbs", True), bar("\u255a", "\u255d")]
    data = ("\r\n".join(lines) + "\r\n").encode("cp437")
    if system is None:
        (ROOT / "FILE_ID.DIZ").write_bytes(data)
    return data


def files(names):
    for name in names:
        path = ROOT / name
        if not path.exists():
            raise SystemExit("fehlt: %s" % name)
        for f in sorted([path] if path.is_file() else path.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts and f.name != ".DS_Store" \
                    and not f.relative_to(ROOT).as_posix().startswith(PRIVATE):
                yield f, f.relative_to(ROOT).as_posix()


def tar_add(tar, name, data, mode=0o644):
    info = tarfile.TarInfo(name)
    info.size, info.mode, info.uname, info.gname = len(data), mode, "root", "root"
    tar.addfile(info, io.BytesIO(data))


def archive(system, zipped=False):
    """Archiv eines Systems. Linux ist ein .tar.gz, mit `zipped` ein .zip (für Dateibereiche von Mailboxen). In jedem .zip liegt
    FILE_ID.DIZ ganz oben, wo eine Mailbox sie sucht."""
    top = "phosphor-bbs-%s" % VERSION
    names = COMMON + EXTRA[system]
    if system == "linux" and not zipped:
        out = DIST / ("%s-linux.tar.gz" % top)
        with tarfile.open(out, "w:gz") as tar:
            for f, rel in files(names):
                data = diz(system) if rel == "FILE_ID.DIZ" else f.read_bytes()
                tar_add(tar, "%s/%s" % (top, rel), data, 0o755 if rel.endswith(EXECUTABLE) else 0o644)
    else:
        out = DIST / ("%s-%s.zip" % (top, system))
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("FILE_ID.DIZ", diz(system))
            for f, rel in files(names):
                info = zipfile.ZipInfo("%s/%s" % (top, rel))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = (0o100755 if rel.endswith(EXECUTABLE) else 0o100644) << 16
                z.writestr(info, diz(system) if rel == "FILE_ID.DIZ" else f.read_bytes())
    return out


def deb_zip(package: Path) -> Path:
    """Das .deb in einem .zip mit FILE_ID.DIZ, damit es sich in einen Dateibereich hochladen lässt."""
    out = DIST / ("phosphor-bbs-%s-debian.zip" % VERSION)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("FILE_ID.DIZ", diz("debian"))
        z.write(package, package.name)
    return out


def targz(entries):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.GNU_FORMAT) as tar:
        dirs = set()
        for name, data, mode in entries:
            parts = name.split("/")[:-1]
            for i in range(1, len(parts) + 1):
                d = "/".join(parts[:i])
                if d not in dirs and d != ".":
                    dirs.add(d)
                    info = tarfile.TarInfo(d)
                    info.type, info.mode, info.uname, info.gname = tarfile.DIRTYPE, 0o755, "root", "root"
                    tar.addfile(info)
            tar_add(tar, name, data, mode)
    return gzip.compress(raw.getvalue(), mtime=0)


def ar_member(name, data):
    head = "%-16s%-12d%-6d%-6d%-8s%-10d`\n" % (name, 0, 0, 0, "100644", len(data))
    return head.encode("ascii") + data + (b"\n" if len(data) % 2 else b"")


def deb():
    control = ("Package: phosphor-bbs\nVersion: %s\nArchitecture: all\nSection: comm\nPriority: optional\n"
               "Depends: python3 (>= 3.9)\nRecommends: lrzsz, 7zip | p7zip-full\nSuggests: python3-asyncssh, dosbox-x\n"
               "Maintainer: Phosphor BBS <noreply@users.noreply.github.com>\n"
               "Description: Telnet-BBS in reinem Python\n Mailbox mit Nachrichten, Dateien, Doors und FidoNet.\n" % VERSION)
    data = [("./usr/lib/python3/dist-packages/%s" % rel, f.read_bytes(), 0o644) for f, rel in files(["phosphor"])]
    data.append(("./usr/bin/phosphor", b'#!/bin/sh\nexec /usr/bin/python3 -m phosphor "$@"\n', 0o755))
    launcher = ("[Desktop Entry]\nType=Application\nName=Phosphor BBS\nComment=Steuer-Oberfläche der BBS\n"
                "Exec=phosphor launch\nTerminal=false\nCategories=Network;\n")
    data.append(("./usr/share/applications/phosphor-bbs.desktop", launcher.encode(), 0o644))
    data.append(("./usr/share/doc/phosphor-bbs/README.md", (ROOT / "README.md").read_bytes(), 0o644))
    data.append(("./usr/share/doc/phosphor-bbs/copyright", (ROOT / "LICENSE").read_bytes(), 0o644))
    out = DIST / ("phosphor-bbs_%s_all.deb" % VERSION)
    out.write_bytes(b"!<arch>\n" + ar_member("debian-binary", b"2.0\n")
                    + ar_member("control.tar.gz", targz([("./control", control.encode(), 0o644)]))
                    + ar_member("data.tar.gz", targz(data)))
    return out


if __name__ == "__main__":
    DIST.mkdir(exist_ok=True)
    diz()
    package = deb()
    for path in [archive(s) for s in EXTRA] + [archive("linux", zipped=True), package, deb_zip(package)]:
        print("%s  %d KB" % (path.relative_to(ROOT), path.stat().st_size // 1024))
