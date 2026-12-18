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
COMMON = ["phosphor", "LICENSE", "README.md", "KONZEPT.md", "pyproject.toml", "docs"]
EXTRA = {
    "windows": ["Phosphor installieren.bat", "Phosphor starten.bat", "Phosphor Pi verbinden.bat", "Entpacker installieren.bat"],
    "macos": ["Phosphor installieren.command", "Phosphor starten.command", "Phosphor Pi verbinden.command", "Zusatzpakete installieren.command", "tools/build_mac_app.sh", "tools/mac_app"],
    "linux": ["phosphor-installieren.sh", "phosphor-gui.sh", "phosphor-pi-verbinden.sh", "Zusatzpakete installieren.command"],
}
EXECUTABLE = (".command", ".sh")
PRIVATE = "phosphor/themes/gehirn/"          # bleibt in der eigenen Mailbox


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


def archive(system):
    top = "phosphor-bbs-%s" % VERSION
    names = COMMON + EXTRA[system]
    if system == "linux":
        out = DIST / ("%s-linux.tar.gz" % top)
        with tarfile.open(out, "w:gz") as tar:
            for f, rel in files(names):
                tar_add(tar, "%s/%s" % (top, rel), f.read_bytes(), 0o755 if rel.endswith(EXECUTABLE) else 0o644)
    else:
        out = DIST / ("%s-%s.zip" % (top, system))
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for f, rel in files(names):
                info = zipfile.ZipInfo("%s/%s" % (top, rel))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = (0o100755 if rel.endswith(EXECUTABLE) else 0o100644) << 16
                z.writestr(info, f.read_bytes())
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
    for path in [archive(s) for s in EXTRA] + [deb()]:
        print("%s  %d KB" % (path.relative_to(ROOT), path.stat().st_size // 1024))
