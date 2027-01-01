"""ANSI-Galerie: Bilder aus `<instanz>/gallery/` mit den Angaben aus ihrem SAUCE-Block."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from . import ansiart, listview
from .menus import action
from .terminal import clean_text, esc
from .theme import read_art

SUFFIXES = (".ans", ".asc")
MAX_SIZE = 512 * 1024
MAX_PICTURES = 500


def sauce(raw: bytes) -> Dict[str, Any]:
    """Titel, Künstler, Gruppe und Breite aus dem SAUCE-Block (die letzten 128 Bytes); leer, wenn keiner da ist."""
    block = raw[-128:]
    if len(block) != 128 or not block.startswith(b"SAUCE00"):
        return {}

    def field(at: int, size: int) -> str:
        return clean_text(block[at:at + size].decode("cp437").replace("\0", " ")).strip()

    width = int.from_bytes(block[96:98], "little") if block[94] == 1 else 0      # nur bei „Character“ ist es die Breite
    return {"title": field(7, 35), "author": field(42, 20), "group": field(62, 20), "width": width}


def pictures(folder: Path) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    try:
        root = folder.resolve()
        paths = sorted(folder.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return []
    for p in paths:
        try:
            if p.suffix.lower() not in SUFFIXES or p.name.startswith(".") or not p.is_file():
                continue
            if root not in p.resolve().parents or p.stat().st_size > MAX_SIZE:     # keine Links nach draußen
                continue
            with p.open("rb") as f:
                f.seek(max(0, p.stat().st_size - 128))
                info = sauce(f.read())
        except OSError:
            continue
        info["path"] = p
        info["title"] = info.get("title") or clean_text(p.stem)
        out.append(info)
    return out[:MAX_PICTURES]


def lines(raw: bytes, width: int = 0) -> List[str]:
    """Das Bild als Pipe-Zeilen. Cursorsprünge der Vorlage werden ins Raster aufgelöst, so bleibt das Blättern heil."""
    grid = ansiart.parse(read_art(raw), width or 80)
    # Zeile für Zeile: jede setzt ihre Farben selbst, denn beim Anzeigen wird nach jeder Zeile zurückgesetzt
    return [ansiart.to_pipe([row], grid["width"]).split("\n")[0] for row in grid["rows"]]


@action("gallery")
async def gallery(s, arg: str) -> None:
    s.activity = "menu"
    found = pictures(Path(s.server.base_dir) / "gallery")
    if not found:
        return await s.say("gallery.none")
    if listview.enabled(s):
        return await _browse_lightbar(s, found)
    size = max(5, s.term.height - 5)
    page = 0
    while True:
        pages = (len(found) - 1) // size + 1
        await s.term.send("|CL")
        await s.head("head_gallery", "gallery.title", keep=True, page=page + 1, pages=pages)
        for n, p in enumerate(found[page * size:(page + 1) * size], page * size + 1):
            by = " / ".join(x for x in (p.get("author"), p.get("group")) if x)
            await s.term.send("|11%3d |15%s |08%s|07\n" % (n, esc(p["title"][:35].ljust(35)), esc(by[:34])))
        raw = (await s.prompt("gallery.prompt", 4)).strip()
        if not raw or raw.upper() == "Q":
            return
        if raw == "+":
            page = (page + 1) % pages
        elif raw.isdigit() and 1 <= int(raw) <= len(found):
            await show_picture(s, found[int(raw) - 1])


def _by(picture: Dict[str, Any]) -> str:
    return " / ".join(x for x in (picture.get("author"), picture.get("group")) if x)


async def _browse_lightbar(s, found: List[Dict[str, Any]]) -> None:
    """Bilderliste mit Lightbar: Enter zeigt das Bild, danach steht der Balken wieder auf ihm."""
    def row(i: int) -> List[str]:
        p = found[i]
        return ["|11%3d |15%s |08%s|07" % (i + 1, esc(p["title"][:35].ljust(35)), esc(_by(p)[:34]))]

    at = 0
    title = listview.plain_title(s.t("gallery.lb.title"))
    while True:
        ev, at = await listview.pick(s, len(found), row, header="|09══[ |15%s|09 ]══|07\n" % esc(title),
                                     hint=s.t("gallery.lb.hint"), start=at, layout=listview.Layout("head_gallery", esc(title)))
        if ev == "back":
            return
        await show_picture(s, found[at])


async def show_picture(s, picture: Dict[str, Any]) -> None:
    try:
        rows = lines(picture["path"].read_bytes(), picture.get("width", 0))
    except (OSError, UnicodeError):
        return await s.say("gallery.broken")
    await s.term.send("|CL")
    step = max(5, s.term.height - 1)
    for start in range(0, len(rows), step):
        await s.term.send("".join(r + "|16|07\n" for r in rows[start:start + step]))
        if start + step < len(rows):
            await s.say("msg.more", nl=False)
            key = await s.term.read_key()
            await s.term.send("|07\r\x1b[K" if s.term.ansi else "|07\n")                  # Weiter-Zeile wieder entfernen
            if key.upper() == "Q" or key == "ESC":
                return
    await s.say("gallery.caption", title=esc(picture["title"]), by=esc(_by(picture)))
    await s.pause()
