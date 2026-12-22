"""Erzeugt die beiden Bilder des Sysop-Chats (`sysopchat_ring`, `sysopchat_split`) für ein Theme.

    python3 tools/sysopchat_art.py            schreibt die Bilder des Standard-Themes
Das Gehirn-Theme ruft `write(...)` aus tools/ansi_gehirn.py mit eigenen Farben und Texten auf.
Aufbau und Marken (`|S1`, `|SN` ...) sind in phosphor/docs/de/34-chat.md beschrieben.
"""
from pathlib import Path
from typing import Dict

ROOT = Path(__file__).resolve().parent.parent
TEXT: Dict[str, Dict[str, str]] = {
    "de": {"title": "S Y S O P - C H A T", "sysop": "Sysop: ", "caller": "Anrufer: ", "hint": "Esc beendet den Chat",
           "ring_title": "Der Sysop wird gerufen", "ring_head": "R U F  A N  D E N  S Y S O P", "from": "Anruf von ",
           "wait": "Wartet seit ", "giveup": "  gibt auf in ", "cancel": "Esc bricht den Ruf ab"},
    "en": {"title": "S Y S O P   C H A T", "sysop": "Sysop: ", "caller": "Caller: ", "hint": "Esc ends the chat",
           "ring_title": "Calling the sysop", "ring_head": "P A G I N G   T H E   S Y S O P", "from": "Call from ",
           "wait": "Waiting for ", "giveup": "  giving up in ", "cancel": "Esc cancels the call"},
}
W = 79                                   # breiter darf kein Bild sein: in der letzten Spalte würden viele Terminals umbrechen
DEFAULT = {"edge": "|01", "frame": "|09", "accent": "|15", "label": "|11", "label2": "|14", "dim": "|08", "bar": "|12"}


def _pad(text: str, width: int) -> str:
    return text + " " * (width - len(text))


def split(lang: str, c: Dict[str, str]) -> str:
    t = TEXT[lang]
    f = c["frame"]
    rows = [c["edge"] + "▀" * W,
            "%s░▒▓ %s%s %s▓▒░  %s|ST%s" % (c["dim"], c["accent"], t["title"], c["dim"], c["label2"], " " * 40)]
    rows.append("")
    top_len = 3 + 1 + len(t["sysop"]) + 20 + 1 + 1
    rows.append("%s╔═╡ %s%s%s|SN%s %s╞%s╗" % (f, c["label"], t["sysop"], c["accent"], " " * 20, f, "═" * (W - 1 - top_len)))
    for i in range(7):
        body = " " * (W - 4)
        if i == 0:
            line = "%s║|07 |S1%s |07%s║" % (f, body, f)
        elif i == 6:
            line = "%s║|07 %s|S2%s |07%s║" % (f, " " * (W - 5), " ", f)
        else:
            line = "%s║|07 %s |07%s║" % (f, body, f)
        rows.append(line)
    mid_len = 3 + 1 + len(t["caller"]) + 20 + 1 + 1
    rows.append("%s╟─╡ %s%s%s|CN%s %s╞%s╢" % (f, c["label2"], t["caller"], c["accent"], " " * 20, f, "─" * (W - 1 - mid_len)))
    for i in range(7):
        if i == 0:
            line = "%s║|07 |U1%s |07%s║" % (f, " " * (W - 4), f)
        elif i == 6:
            line = "%s║|07 %s|U2%s |07%s║" % (f, " " * (W - 5), " ", f)
        else:
            line = "%s║|07 %s |07%s║" % (f, " " * (W - 4), f)
        rows.append(line)
    rows.append("%s╚%s╝|07" % (f, "═" * (W - 2)))
    rows += ["", "", "", "%s%s|07" % (c["dim"], t["hint"])]
    return "\n".join(rows) + "\n"


def ring(lang: str, c: Dict[str, str]) -> str:
    t = TEXT[lang]
    f = c["frame"]

    def box(text: str) -> str:
        return "%s║|07%s%s║|07" % (f, text, " " * (W - 2 - _visible(text)))

    head = " %s " % t["ring_title"]
    rows = [c["edge"] + "▀" * W, "%s░▒▓ %s%s %s▓▒░" % (c["dim"], c["accent"], t["ring_head"], c["dim"]), "",
            "%s╔═╡%s%s%s╞%s╗" % (f, c["accent"], head, f, "═" * (W - 5 - len(head))),
            box(""), box("  %s%s%s|CN%s" % (c["label"], t["from"], c["accent"], " " * 20)), box(""),
            box("  |BA%s" % (" " * 30)), box(""),
            box("  %s%s%s|WT%s%s%s|WL%s" % (c["label"], t["wait"], c["accent"], " " * 5, c["label"] + t["giveup"], c["accent"], " " * 5)),
            box(""), "%s╚%s╝|07" % (f, "═" * (W - 2))]
    rows += [""] * 11 + ["%s%s|07" % (c["dim"], t["cancel"])]
    return "\n".join(rows) + "\n"


def _visible(text: str) -> int:
    """Sichtbare Zeichen, die Marken ergänzen ihre Feldbreite (|CN 20, |BA 30 ...)."""
    import re
    n = len(re.sub(r"\|[0-9A-Z]{2}", "", text))
    return n


def write(folder: Path, colors: Dict[str, str], texts: Dict[str, Dict[str, str]] = None) -> None:
    """`texts` ersetzt einzelne Beschriftungen je Sprache (z. B. {"de": {"title": "..."}})."""
    folder.mkdir(parents=True, exist_ok=True)
    for lang in TEXT:
        saved = dict(TEXT[lang])
        TEXT[lang].update((texts or {}).get(lang, {}))
        try:
            (folder / ("sysopchat_split.%s.ans" % lang)).write_text(split(lang, colors), encoding="utf-8")
            (folder / ("sysopchat_ring.%s.ans" % lang)).write_text(ring(lang, colors), encoding="utf-8")
        finally:
            TEXT[lang].clear()
            TEXT[lang].update(saved)


if __name__ == "__main__":
    write(ROOT / "phosphor" / "themes" / "default" / "screens", DEFAULT)
    print("geschrieben")
