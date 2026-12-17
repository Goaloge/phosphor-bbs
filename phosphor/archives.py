"""Archive lesen und entpacken. ZIP und TAR (auch .tar.gz/.bz2/.xz) kann Python selbst, alles andere läuft über Programme, die in
`archivers` eingetragen sind: je Zeile  „endungen | anzeigen | entpacken | eine Datei holen“  mit {archive}, {dir} und {member}.

Schutz: entpackt wird nur in einen frischen temporären Ordner; Grenzen für Gesamtgröße, Anzahl und Kompressionsverhältnis; Pfade aus dem
Archiv dürfen den Ordner nicht verlassen; Links und Sonderdateien werden nicht angelegt bzw. verworfen; Programme laufen ohne Shell, ohne
Eingabe und mit Zeitlimit; aus einem Archiv wird nichts ausgeführt. Bei externen Programmen lassen sich Pfade erst nach dem Entpacken
prüfen: dort hängt der Schutz gegen Ausbrechen auch am Programm selbst (aktuelle Versionen von unrar, 7z und Co. verhindern das).
"""
from __future__ import annotations

import logging
import os
import shlex
import shutil
import stat
import subprocess
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, Dict, List, Optional, Sequence, Tuple

log = logging.getLogger("phosphor.archives")

DEFAULT_ARCHIVERS = [
    "rar | unrar l -p- {archive} | unrar x -p- -o- {archive} {dir}/ | unrar e -p- -o- {archive} {member} {dir}/",
    "7z | 7z l {archive} | 7z x -y -o{dir} {archive} | 7z e -y -r -o{dir} {archive} {member}",
    "arj | arj l {archive} | arj x -y {archive} {dir}/ | arj e -y {archive} {dir}/ {member}",
    "lzh,lha | lha l {archive} | lha xw={dir} {archive} |",
    "zoo | zoo l {archive} | zoo x// {archive} |",
    "cab | cabextract -l {archive} | cabextract -q -d {dir} {archive} |",
]
_TAR_ENDINGS = (".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")
TIMEOUT = 120
OUTPUT_MAX = 200_000


# Ersatz, wenn das eingetragene Programm fehlt: (Programmnamen, Endungen, anzeigen, entpacken, eine Datei). Reihenfolge = Vorrang.
_SEVEN = ("l {archive}", "x -y -o{dir} {archive}", "e -y -r -o{dir} {archive} {member}")
_BSDTAR = ("-tvf {archive}", "-xf {archive} -C {dir}", "-xf {archive} -C {dir} {member}")
FALLBACKS = [
    (("7zz", "7z"), (".7z", ".arj", ".lzh", ".lha", ".rar", ".cab"), _SEVEN),
    (("7za",), (".7z", ".cab"), _SEVEN),                    # die kleine Ausgabe kann kein ARJ, LHA oder RAR
    (("bsdtar",), (".7z", ".lzh", ".lha", ".rar", ".cab"), _BSDTAR),
]


def find_program(name: str) -> Optional[str]:
    """Wie `which`, dazu die üblichen Orte, die beim Start per Doppelklick oder unter Windows nicht im Suchpfad stehen."""
    extra = ["/opt/homebrew/bin", "/usr/local/bin"]
    if os.name == "nt":
        extra = [os.path.join(os.environ.get(v, ""), "7-Zip") for v in ("ProgramFiles", "ProgramFiles(x86)") if os.environ.get(v)]
    hit = shutil.which(name) or shutil.which(name, path=os.pathsep.join(extra))
    if not hit and name == "bsdtar" and os.name == "nt":      # Windows 10 und neuer: tar.exe ist bsdtar
        hit = shutil.which(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "tar.exe"))
    return hit


def command(ext: str, op: int, archivers: Sequence[str]) -> str:
    """Befehlsvorlage für `ext` (0 anzeigen, 1 entpacken, 2 eine Datei): die eingetragene, sonst ein vorhandener Ersatz.

    Ersetzt wird, wenn das Programm fehlt oder die Spalte leer ist (bei LHA etwa „eine Datei holen“)."""
    configured = parse_archivers(archivers)[ext][op]
    words = shlex.split(configured)
    if words and find_program(words[0]):
        return configured
    for names, endings, templates in FALLBACKS:
        if ext in endings:
            path = next((p for p in map(find_program, names) if p), None)
            if path:
                return shlex.quote(path) + " " + templates[op]
    return configured


COMMON = (".7z", ".arj", ".lha", ".lzh", ".rar")            # dafür lohnt eine Warnung; ZOO und Co. sind zu selten


def missing(archivers: Sequence[str]) -> List[str]:
    """Verbreitete Formate, die sich hier nicht entpacken lassen (Endungen ohne Punkt)."""
    try:
        known = parse_archivers(archivers)
    except ValueError:
        return []
    out = []
    for ext in COMMON:
        if ext in known:
            words = shlex.split(command(ext, 1, archivers))
            if not words or find_program(words[0]) is None:
                out.append(ext[1:])
    return out


def missing_hint(names: List[str]) -> str:
    how = ("„Entpacker installieren.bat“ ausführen oder: winget install 7zip.7zip" if os.name == "nt"
           else "„Zusatzpakete installieren.command“ ausführen oder das Paket 7-Zip (7zip, p7zip) installieren")
    return "Kein Entpacker für %s. Uploads gehen, aber ohne Beschreibung aus dem Archiv. Abhilfe: %s." % (
        ", ".join(n.upper() for n in names), how)


class ArchiveError(Exception):
    """`reason` ist ein kurzer Schlüssel: unknown, broken, encrypted, unsafe, toobig, toomany, ratio, noprogram, failed, timeout."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def parse_archivers(lines: Sequence[str]) -> Dict[str, Tuple[str, str, str]]:
    """{endung: (anzeigen, entpacken, eine Datei)}. Wirft ValueError bei einer unbrauchbaren Zeile."""
    out: Dict[str, Tuple[str, str, str]] = {}
    for line in lines:
        parts = [p.strip() for p in line.split("|")]
        if len(parts) != 4 or not parts[0] or not parts[2]:
            raise ValueError("Zeile braucht „endungen | anzeigen | entpacken | eine Datei“: %s" % line[:60])
        for cmd in parts[1:]:
            shlex.split(cmd)
        if "{archive}" not in parts[2]:
            raise ValueError("Im Entpack-Befehl fehlt {archive}: %s" % line[:60])
        for ext in parts[0].lower().split(","):
            ext = ext.strip().lstrip(".")
            if ext:
                out["." + ext] = (parts[1], parts[2], parts[3])
    return out


def kind(name: str, archivers: Sequence[str] = DEFAULT_ARCHIVERS) -> str:
    """'zip', 'tar', eine Endung eines externen Programms oder '' (kein Archiv)."""
    low = name.lower()
    if low.endswith(".zip"):
        return "zip"
    if low.endswith(_TAR_ENDINGS):
        return "tar"
    ext = os.path.splitext(low)[1]
    try:
        return ext if ext in parse_archivers(archivers) else ""
    except ValueError:
        return ""


def _safe_member(name: str) -> Optional[PurePosixPath]:
    """Relativer Pfad im Archiv oder None, wenn er aus dem Zielordner führen würde."""
    name = name.replace("\\", "/")
    p = PurePosixPath(name)
    if not name or name.startswith("/") or ".." in p.parts or (p.parts and ":" in p.parts[0]) or "\0" in name:
        return None
    return p


def _limits(cfg: Any) -> Tuple[int, int, int]:
    return cfg.extract_max_mb * 1024 * 1024, cfg.extract_max_files, cfg.extract_max_ratio


def _argv(template: str, **values: str) -> List[str]:
    args = shlex.split(template)
    if not args:
        raise ArchiveError("noprogram")
    for key, value in values.items():
        args = [a.replace("{%s}" % key, value) for a in args]
    program = find_program(args[0])
    if program is None:
        raise ArchiveError("noprogram")
    args[0] = program
    return args


def entries(path: Path, name: str, cfg: Any) -> List[Tuple[str, int, bool]]:
    """(Name, Größe, ist Ordner) für ZIP und TAR."""
    what = kind(name, cfg.archivers)
    try:
        if what == "zip":
            with zipfile.ZipFile(path) as zf:
                return [(i.filename, i.file_size, i.is_dir()) for i in zf.infolist()]
        if what == "tar":
            out = []
            with tarfile.open(path, "r:*") as tf:
                for m in tf:
                    out.append((m.name, m.size, m.isdir()))
                    if len(out) > 100_000:
                        break
            return out
    except (zipfile.BadZipFile, tarfile.TarError, OSError, EOFError, RuntimeError, NotImplementedError, ValueError):
        raise ArchiveError("broken")
    raise ArchiveError("unknown")


def listing(path: Path, name: str, cfg: Any) -> List[str]:
    """Ausgabe des externen Anzeigeprogramms, ohne Steuerzeichen und begrenzt."""
    what = kind(name, cfg.archivers)
    if what in ("", "zip", "tar"):
        raise ArchiveError("unknown")
    argv = _argv(command(what, 0, cfg.archivers), archive=os.path.abspath(str(path)))
    with tempfile.TemporaryFile() as out:
        try:
            subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.DEVNULL, timeout=30, cwd=tempfile.gettempdir())
        except subprocess.TimeoutExpired:
            raise ArchiveError("timeout")
        except OSError:
            raise ArchiveError("noprogram")
        out.seek(0)
        text = out.read(OUTPUT_MAX).decode("utf-8", "replace")
    return ["".join(c for c in line if c.isprintable()) for line in text.splitlines()]


def _copy(src: Any, target: Path, budget: int) -> int:
    """Kopiert höchstens `budget` Bytes (die Angaben im Archiv können lügen)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    with open(str(target), "xb") as out:
        for chunk in iter(lambda: src.read(1 << 16), b""):
            total += len(chunk)
            if total > budget:
                raise ArchiveError("toobig")
            out.write(chunk)
    return total


def _extract_builtin(path: Path, what: str, target: Path, cfg: Any) -> None:
    max_bytes, max_files, max_ratio = _limits(cfg)
    used = count = 0
    try:
        if what == "zip":
            with zipfile.ZipFile(path) as zf:
                infos = [i for i in zf.infolist() if not i.is_dir()]
                if len(infos) > max_files:
                    raise ArchiveError("toomany")
                declared = sum(i.file_size for i in infos)
                if declared > max_bytes:
                    raise ArchiveError("toobig")
                if declared > 10 * 1024 * 1024 and declared > max_ratio * max(1, path.stat().st_size):
                    raise ArchiveError("ratio")
                for info in infos:
                    member = _safe_member(info.filename)
                    if member is None:
                        raise ArchiveError("unsafe")
                    if stat.S_ISLNK(info.external_attr >> 16):
                        continue
                    if info.flag_bits & 1:
                        raise ArchiveError("encrypted")
                    dest = target.joinpath(*member.parts)
                    if dest.exists():
                        continue
                    with zf.open(info) as src:
                        used += _copy(src, dest, max_bytes - used)
        else:
            with tarfile.open(path, "r:*") as tf:
                for m in tf:
                    if not m.isfile():                              # Ordner entstehen mit den Dateien; Links und Geräte nie
                        continue
                    count += 1
                    if count > max_files:
                        raise ArchiveError("toomany")
                    member = _safe_member(m.name)
                    if member is None:
                        raise ArchiveError("unsafe")
                    dest = target.joinpath(*member.parts)
                    if dest.exists():
                        continue
                    used += _copy(tf.extractfile(m), dest, max_bytes - used)
                    if used > 10 * 1024 * 1024 and used > max_ratio * max(1, path.stat().st_size):
                        raise ArchiveError("ratio")
    except (zipfile.BadZipFile, tarfile.TarError, EOFError, RuntimeError, NotImplementedError, ValueError):
        raise ArchiveError("broken")
    except OSError:
        raise ArchiveError("failed")


def _measure(folder: Path) -> Tuple[int, int]:
    size = count = 0
    for root, _dirs, files in os.walk(str(folder)):
        for f in files:
            try:
                size += os.lstat(os.path.join(root, f)).st_size
                count += 1
            except OSError:
                pass
    return size, count


def _run_guarded(argv: List[str], folder: Path, cfg: Any) -> None:
    """Programm starten und dabei Größe und Anzahl im Zielordner überwachen."""
    max_bytes, max_files, _ratio = _limits(cfg)
    try:
        proc = subprocess.Popen(argv, cwd=str(folder), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        raise ArchiveError("noprogram")
    end = time.monotonic() + TIMEOUT
    try:
        while True:
            try:
                proc.wait(0.2)
                done = True
            except subprocess.TimeoutExpired:
                done = False
            size, count = _measure(folder)
            if size > max_bytes:
                raise ArchiveError("toobig")
            if count > max_files:
                raise ArchiveError("toomany")
            if done:
                break
            if time.monotonic() > end:
                raise ArchiveError("timeout")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    if proc.returncode != 0:
        raise ArchiveError("failed")


def _drop_specials(folder: Path) -> None:
    """Alles entfernen, was keine normale Datei und kein Ordner ist (Links, Geräte, Pipes)."""
    for root, dirs, files in os.walk(str(folder)):
        for entry in dirs + files:
            p = os.path.join(root, entry)
            mode = os.lstat(p).st_mode
            if not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
                os.unlink(p)


def extract(path: Path, name: str, target: Path, cfg: Any) -> List[Path]:
    """Alles nach `target` (ein leerer, frischer Ordner) entpacken; liefert die Dateien. Wirft ArchiveError."""
    what = kind(name, cfg.archivers)
    if not what:
        raise ArchiveError("unknown")
    if what in ("zip", "tar"):
        _extract_builtin(Path(path), what, Path(target), cfg)
    else:
        argv = _argv(command(what, 1, cfg.archivers), archive=os.path.abspath(str(path)), dir=str(target))
        _run_guarded(argv, Path(target), cfg)
    _drop_specials(Path(target))
    return sorted(p for p in Path(target).rglob("*") if p.is_file())


def member_text(path: Path, name: str, wanted: str, cfg: Any) -> bytes:
    """Die ersten Bytes einer bestimmten Datei (z. B. FILE_ID.DIZ) aus einem TAR oder externen Archiv; b'' wenn es nicht geht."""
    what = kind(name, cfg.archivers)
    try:
        if what == "tar":
            with tarfile.open(path, "r:*") as tf:
                for n, m in enumerate(tf):
                    if m.isfile() and os.path.basename(m.name).lower() == wanted:
                        return tf.extractfile(m).read(4000)
                    if n > 5000:
                        break
            return b""
        if what in ("", "zip"):
            return b""
        template = command(what, 2, cfg.archivers)
        if not template:
            return b""
        with tempfile.TemporaryDirectory() as tmp:
            for member in (wanted.upper(), wanted):
                argv = _argv(template, archive=os.path.abspath(str(path)), dir=tmp, member=member)
                try:
                    _run_guarded(argv, Path(tmp), cfg)
                except ArchiveError as exc:
                    if exc.reason != "failed":
                        return b""
                _drop_specials(Path(tmp))
                hit = next((p for p in Path(tmp).rglob("*") if p.is_file() and p.name.lower() == wanted), None)
                if hit:
                    with open(str(hit), "rb") as f:
                        return f.read(4000)
    except (ArchiveError, tarfile.TarError, OSError, EOFError, ValueError):
        pass
    return b""
