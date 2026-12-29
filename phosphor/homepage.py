"""Homepage des Web-Zugangs: Inhalt aus `config/homepage.json`, Aussehen aus `themes/<Theme>/web/`.

Ein Webdesign sind `web.json` (Farben), `style.css` (Zusätze) und wahlweise `logo.png`; die eigenen Dateien
der Instanz gehen vor den mitgelieferten. Das Kopfbild ist eine Anzeigedatei des Themes, als SVG gezeichnet.
Gezeigt wird nur, was auch ein Gast sehen darf."""
from __future__ import annotations

import base64
import html
import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import colordesc
from . import ansiart
from .theme import PKG_THEMES, read_art

NAME = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
ART_NAME = re.compile(r"^[A-Za-z0-9_-]{1,40}(\.[a-z]{2})?\.ans$")
COLORS = {"bg": "#05070a", "panel": "#0d141c", "text": "#c8d6e5", "accent": "#4ade80", "link": "#7dd3fc"}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
FLAGS = {"enabled": False, "show_terminal": True, "show_address": True, "show_stats": True, "show_files": True,
         "show_oneliners": False, "embed_terminal": False}
TEXTS = {"design": (32, ""), "title": (80, ""), "tagline": (160, ""), "intro": (2000, ""), "news": (6000, ""),
         "address": (120, ""), "art": (60, "banner.ans"), "lang": (2, "")}
LOGO_TYPES = {"png": ("image/png", b"\x89PNG"), "jpg": ("image/jpeg", b"\xff\xd8\xff"),
              "gif": ("image/gif", b"GIF8"), "webp": ("image/webp", b"RIFF")}
MAX_LOGO, MAX_CSS = 512 * 1024, 20000
VGA = ("#000000", "#0000aa", "#00aa00", "#00aaaa", "#aa0000", "#aa00aa", "#aa5500", "#aaaaaa",
       "#555555", "#5555ff", "#55ff55", "#55ffff", "#ff5555", "#ff55ff", "#ffff55", "#ffffff")
WORDS = {
    "de": {"terminal": "Im Browser anrufen", "address": "Anwählen", "news": "Neuigkeiten", "files": "Neue Dateien",
           "stats": "Zahlen", "users": "Mitglieder", "calls": "Anrufe", "messages": "Nachrichten", "filecount": "Dateien",
           "oneliners": "Oneliner", "none": "Noch nichts da."},
    "en": {"terminal": "Connect in your browser", "address": "Dial in", "news": "News", "files": "New files",
           "stats": "Numbers", "users": "members", "calls": "calls", "messages": "messages", "filecount": "files",
           "oneliners": "Oneliners", "none": "Nothing yet."},
}


def settings(base: Path) -> Dict[str, Any]:
    try:
        raw = json.loads((Path(base) / "config" / "homepage.json").read_text(encoding="utf-8"))
        assert isinstance(raw, dict)
    except (OSError, ValueError, AssertionError):
        raw = {}
    return clean(raw)


def clean(raw: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {k: bool(raw.get(k, v)) for k, v in FLAGS.items()}
    for k, (size, default) in TEXTS.items():
        value = raw.get(k, default)
        out[k] = str(value).replace("\r", "")[:size] if isinstance(value, str) else default
    if not NAME.match(out["design"]):
        out["design"] = ""
    if out["art"] and not ART_NAME.match(out["art"]):
        out["art"] = TEXTS["art"][1]
    return out


def dirs(base: Path, design: str) -> List[Path]:
    """Theme-Ordner in der Reihenfolge, in der gesucht wird."""
    found = [Path(base) / "themes" / design, PKG_THEMES / design, PKG_THEMES / "default"]
    return [d for d in found if d.is_dir()]


def look(base: Path, design: str, own: bool = True) -> Dict[str, Any]:
    """Farben, Zusatz-CSS und Logo eines Designs. `own=False`: nur, was mitgeliefert ist."""
    colors, css, logo = dict(COLORS), "", None
    for d in reversed(dirs(base, design)):
        if not own and d == Path(base) / "themes" / design:
            continue
        web = d / "web"
        try:
            data = json.loads((web / "web.json").read_text(encoding="utf-8"))
            colors.update({k: v for k, v in data.items() if k in COLORS and isinstance(v, str) and HEX.match(v)})
        except (OSError, ValueError, AttributeError):
            pass
        try:
            css = (web / "style.css").read_text(encoding="utf-8")[:MAX_CSS]
        except (OSError, ValueError):
            pass
        for ext in LOGO_TYPES:
            if (web / ("logo." + ext)).is_file():
                logo = web / ("logo." + ext)
    return {"colors": colors, "css": css, "logo": logo}


def stylesheet(base: Path, design: str) -> str:
    l = look(base, design)
    root = ":root{%s}\n" % "".join("--%s:%s;" % kv for kv in l["colors"].items())
    return root + (Path(__file__).parent / "web" / "home.css").read_text(encoding="utf-8") + "\n" + l["css"]


def art_svg(base: Path, design: str, name: str, lang: str, bbs_name: str) -> str:
    """Eine Anzeigedatei als SVG (Zelle 8 × 16). Halbblöcke werden gezeichnet, nicht geschrieben."""
    if not name:
        return ""
    stem = name[:-4].split(".")[0]
    for d in dirs(base, design):
        for candidate in (name, "%s.%s.ans" % (stem, lang), stem + ".ans"):
            path = d / "screens" / candidate
            if path.is_file() and path.stat().st_size <= 65536:
                text = read_art(path.read_bytes()).replace("|BN", bbs_name)
                grid = ansiart.parse(re.sub(r"\|[A-Z]{2}(?<!\|CL)(?<!\|CR)(?<!\|RS)(?<!\|PI)", "", text))
                return _svg(grid["rows"])
    return ""


def _svg(rows: List[Dict[str, str]]) -> str:
    rows = rows[:60]
    while rows and not rows[-1]["c"].strip():
        rows = rows[:-1]
    if not rows:
        return ""
    width = max(len(r["c"].rstrip()) for r in rows) or 1
    out = ['<svg class="art" viewBox="0 0 %d %d" role="img" aria-label="ANSI" xmlns="http://www.w3.org/2000/svg">'
           % (width * 8, len(rows) * 16)]

    def rect(x: float, y: float, w: float, h: float, color: int) -> None:
        out.append('<rect x="%g" y="%g" width="%g" height="%g" fill="%s"/>' % (x, y, w, h, VGA[color]))

    shapes = {"█": (0, 0, 8, 16), "▀": (0, 0, 8, 8), "▄": (0, 8, 8, 8), "▌": (0, 0, 4, 16), "▐": (4, 0, 4, 16),
              "■": (1, 5, 6, 6)}
    for y, row in enumerate(rows):
        for x, ch in enumerate(row["c"][:width]):
            fg, bg = int(row["f"][x], 16), int(row["b"][x])
            px, py = x * 8, y * 16
            if bg:
                rect(px, py, 8, 16, bg)
            if ch == " ":
                continue
            if ch in shapes:
                dx, dy, w, h = shapes[ch]
                rect(px + dx, py + dy, w, h, fg)
            elif ch in "░▒▓":
                out.append('<rect x="%d" y="%d" width="8" height="16" fill="%s" fill-opacity="%g"/>'
                           % (px, py, VGA[fg], {"░": .25, "▒": .5, "▓": .75}[ch]))
            else:
                out.append('<text x="%d" y="%d" fill="%s">%s</text>' % (px, py + 12, VGA[fg], html.escape(ch)))
    out.append("</svg>")
    return "".join(out)


def public_data(db: Any) -> Dict[str, Any]:
    """Nur, was ein Gast sehen darf."""
    files: List[Dict[str, Any]] = []
    for area in db.file_areas(0, 0):
        for f in db.list_files(area["id"])[-10:]:
            files.append({"name": f["name"], "about": colordesc.strip(f.get("description") or "").split("\n")[0][:120],
                          "area": area["name"], "size": f["size"], "at": f["uploaded"]})
    files.sort(key=lambda f: f["at"], reverse=True)
    return {"stats": db.stats(), "files": files[:8], "oneliners": db.recent_oneliners(8)}


def _size(n: int) -> str:
    return "%d B" % n if n < 1024 else "%d KB" % (n // 1024) if n < 1024 * 1024 else "%.1f MB" % (n / 1048576)


def _paragraphs(text: str) -> str:
    return "".join("<p>%s</p>" % html.escape(p.strip()).replace("\n", "<br>") for p in re.split(r"\n\s*\n", text) if p.strip())


def render(base: Path, cfg: Any, db: Any, conf: Optional[Dict[str, Any]] = None, inline: bool = False) -> str:
    """Die Seite. `inline` (Vorschau in der Oberfläche): CSS und Logo stehen in der Seite selbst."""
    c = conf or settings(base)
    design = c["design"] or cfg.theme
    lang = c["lang"] if c["lang"] in WORDS else next((x for x in cfg.languages if x in WORDS), "en")
    w, e = WORDS[lang], html.escape
    title = c["title"] or cfg.bbs_name
    data = public_data(db)
    logo = look(base, design)["logo"]
    head = ['<!DOCTYPE html><html lang="%s"><head><meta charset="utf-8">' % lang,
            '<meta name="viewport" content="width=device-width, initial-scale=1"><title>%s</title>' % e(title),
            "<style>%s</style>" % stylesheet(base, design) if inline else '<link rel="stylesheet" href="/home.css">',
            "</head><body><main>", "<header>"]
    if logo:
        src = "/logo"
        if inline:
            src = "data:%s;base64,%s" % (LOGO_TYPES[logo.suffix[1:]][0], base64.b64encode(logo.read_bytes()).decode())
        head.append('<img class="logo" src="%s" alt="">' % src)
    head.append(art_svg(base, design, c["art"], lang, cfg.bbs_name))
    head.append("<h1>%s</h1>" % e(title))
    if c["tagline"]:
        head.append('<p class="tagline">%s</p>' % e(c["tagline"]))
    head.append("</header>")
    body: List[str] = []

    def card(name: str, content: str, extra: str = "") -> None:
        body.append('<section class="card %s"><h2>%s</h2>%s</section>' % (extra, e(name), content))

    if c["intro"]:
        body.append('<section class="card intro">%s</section>' % _paragraphs(c["intro"]))
    if c["show_terminal"] and cfg.web_terminal:
        if c["embed_terminal"]:                              # das Terminal erscheint in der Seite, erst beim Klick (belegt sonst einen Platz)
            # der Rahmen: zwei Bilder des Themes, im ANSI-Editor änderbar (term_top, term_bottom)
            top, bottom = (art_svg(base, design, "term_%s.ans" % part, lang, cfg.bbs_name) for part in ("top", "bottom"))
            body.append('<p class="call"><a class="button" href="/terminal" target="bbsterm">%s</a></p>'
                        '<div class="frame">%s<iframe class="term" name="bbsterm" title="%s"></iframe>%s</div>'
                        % (e(w["terminal"]), top, e(title), bottom))
        else:
            body.append('<p class="call"><a class="button" href="/terminal">%s</a></p>' % e(w["terminal"]))
    if c["show_address"]:
        host = c["address"] or "localhost"
        lines = []
        for label, port in (("Telnet", getattr(cfg, "port", 0)), ("SSH", getattr(cfg, "ssh_port", 0))):
            if port:
                lines.append("<dt>%s</dt><dd><code>%s %d</code></dd>" % (label, e(host), port))
        if lines:
            card(w["address"], "<dl>%s</dl>" % "".join(lines))
    if c["news"]:
        card(w["news"], _paragraphs(c["news"]), "news")
    if c["show_files"]:
        rows = "".join("<li><b>%s</b> <span>%s · %s · %s</span><br>%s</li>" % (
            e(f["name"]), e(f["area"]), _size(f["size"]), time.strftime("%d.%m.%Y", time.localtime(f["at"])), e(f["about"]))
            for f in data["files"])
        card(w["files"], "<ul>%s</ul>" % rows if rows else "<p>%s</p>" % e(w["none"]))
    if c["show_oneliners"] and data["oneliners"]:
        card(w["oneliners"], "<ul>%s</ul>" % "".join(
            "<li><b>%s</b> %s</li>" % (e(str(o.get("handle", ""))), e(str(o.get("text", "")))) for o in data["oneliners"]))
    if c["show_stats"]:
        s = data["stats"]
        card(w["stats"], '<div class="stats">%s</div>' % "".join(
            "<div><b>%d</b><span>%s</span></div>" % (s[k], e(w[n])) for k, n in
            (("users", "users"), ("calls_total", "calls"), ("messages", "messages"), ("files", "filecount"))))
    return "".join(head) + "".join(body) + "<footer>Phosphor BBS</footer></main></body></html>"
