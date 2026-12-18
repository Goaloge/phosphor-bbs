"""Farbe des Lightbar-Balkens (Hintergrund + Vordergrund als Farbcodes, zum Beispiel `|17|15` = weiß auf blau).

Reihenfolge: eigene Wahl des Anrufers im Profil, dann die Einstellung `bar_color` der BBS, dann das Theme (Textschlüssel
`bar.color` in `lang/*.json`), sonst weiß auf blau. Jeder Wert ist ein Name aus PRESETS oder ein Code wie `|20|14`."""
import re
from typing import Optional

DEFAULT = "|17|15"
# Name -> Farbcodes. Hintergründe |16-|23 (schwarz, blau, grün, türkis, rot, violett, braun, hellgrau), Vordergrund |00-|15.
PRESETS = {
    "blue": "|17|15", "cyan": "|19|00", "green": "|18|15", "red": "|20|15", "magenta": "|21|15",
    "brown": "|22|14", "gray": "|23|00", "black": "|16|11",
}
_RAW = re.compile(r"^\|(1[6-9]|2[0-3])\|(0\d|1[0-5])$")


def resolve(value: object) -> Optional[str]:
    """Farbcodes zu einem Namen oder Code; None, wenn der Wert nichts Gültiges ist."""
    text = str(value or "").strip()
    if text.lower() in PRESETS:
        return PRESETS[text.lower()]
    return text if _RAW.match(text) else None


def name_of(code: str) -> str:
    """Name der Voreinstellung zu einem Code, sonst der Code selbst."""
    for name, value in PRESETS.items():
        if value == code:
            return name
    return code


def bar(s=None) -> str:
    """Farbcodes des Balkens für diese Sitzung."""
    if s is None:
        return DEFAULT
    user = getattr(s, "user", None) or {}
    server = getattr(s, "server", None)
    cfg = getattr(getattr(server, "config", None), "bar_color", "")
    theme = ""
    try:
        theme = s.t("bar.color")
        if theme == "bar.color":                         # Schlüssel nicht vorhanden
            theme = ""
    except Exception:
        theme = ""
    for value in (user.get("bar_color", ""), cfg, theme):
        code = resolve(value)
        if code:
            return code
    return DEFAULT
