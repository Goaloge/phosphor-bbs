"""Erzeugt die Bilder der BBS-Liste für ein Theme: `head_bbslist` (Kopf über der Liste) und `bbs_detail` (Karte eines Eintrags).

    python3 tools/bbslist_art.py            schreibt die Bilder des Standard-Themes
Das Gehirn-Theme ruft `write(...)` aus tools/ansi_gehirn.py mit eigenen Farben und Texten auf.
In `bbs_detail` setzt die BBS ein: |XN Name, |XH Adresse, |XP Port, |XS Sysop, |XW Software, |XD Info, |XA eingetragen von.
"""
from pathlib import Path
from typing import Dict

ROOT = Path(__file__).resolve().parent.parent
W = 79
TEXT: Dict[str, Dict[str, str]] = {
    "de": {"head": "B B S - L I S T E", "detail": "B B S - E I N T R A G", "name": "Name", "addr": "Adresse", "sysop": "Sysop",
           "soft": "Software", "info": "Info", "adder": "Eingetragen von"},
    "en": {"head": "B B S   L I S T", "detail": "B B S   E N T R Y", "name": "Name", "addr": "Address", "sysop": "Sysop",
           "soft": "Software", "info": "Info", "adder": "Added by"},
}
DEFAULT = {"edge": "|01", "accent": "|15", "label": "|11", "dim": "|08", "value": "|15", "rule": "|09"}


def head(lang: str, c: Dict[str, str]) -> str:
    t = TEXT[lang]
    return "%s%s\n%s░▒▓ %s%s %s▓▒░\n" % (c["edge"], "▀" * W, c["dim"], c["accent"], t["head"], c["dim"])


def detail(lang: str, c: Dict[str, str]) -> str:
    t = TEXT[lang]
    lab = lambda key: "  %s%s" % (c["label"], (t[key] + ":").ljust(17))
    rows = [c["edge"] + "▀" * W, "%s░▒▓ %s%s %s▓▒░" % (c["dim"], c["accent"], t["detail"], c["dim"]), "",
            lab("name") + c["value"] + "|XN", lab("addr") + c["value"] + "|XH" + c["dim"] + ":" + c["value"] + "|XP",
            lab("sysop") + c["value"] + "|XS", lab("soft") + c["value"] + "|XW", lab("info") + c["value"] + "|XD",
            lab("adder") + c["value"] + "|XA", "", c["rule"] + "─" * W + "|07"]
    return "\n".join(rows) + "\n"


def write(folder: Path, colors: Dict[str, str], texts: Dict[str, Dict[str, str]] = None) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for lang in TEXT:
        saved = dict(TEXT[lang])
        TEXT[lang].update((texts or {}).get(lang, {}))
        try:
            (folder / ("head_bbslist.%s.ans" % lang)).write_text(head(lang, colors), encoding="utf-8")
            (folder / ("bbs_detail.%s.ans" % lang)).write_text(detail(lang, colors), encoding="utf-8")
        finally:
            TEXT[lang].clear()
            TEXT[lang].update(saved)


if __name__ == "__main__":
    write(ROOT / "phosphor" / "themes" / "default" / "screens", DEFAULT)
    print("geschrieben")
