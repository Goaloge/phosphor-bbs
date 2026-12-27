"""Erzeugt die Kopfbilder der einfachen Seiten (Ruhmeshalle, Wer ist online, Letzte Anrufer ...) für ein Theme.

    python3 tools/page_heads.py            schreibt die Bilder des Standard-Themes
Jedes Bild hat zwei Zeilen (Kante und Schriftzug) und liegt als `head_<seite>.<sprache>.ans` im Ordner screens. Das Gehirn-Theme
ruft `PAGES` aus tools/ansi_gehirn.py mit eigenen Titeln und seiner Blutkante auf.
"""
from pathlib import Path
from typing import Dict, Tuple

ROOT = Path(__file__).resolve().parent.parent
W = 79
# Seite -> (deutscher Titel, englischer Titel); Gehirn nimmt eigene Titel (GEHIRN)
PAGES: Dict[str, Tuple[str, str]] = {
    "head_toplists": ("RUHMESHALLE", "HALL OF FAME"),
    "head_who": ("WER IST ONLINE", "WHO'S ONLINE"),
    "head_callers": ("LETZTE ANRUFER", "LAST CALLERS"),
    "head_userlist": ("BENUTZERLISTE", "USER LIST"),
    "head_oneliners": ("ONE-LINER", "ONE-LINERS"),
    "head_poll": ("UMFRAGEN", "POLLS"),
    "head_profile": ("MEINE DATEN", "MY PROFILE"),
    "head_nodelist": ("NODELIST", "NODELIST"),
    "head_mail": ("PRIVATE POST", "PRIVATE MAIL"),
    "head_read": ("NACHRICHT", "MESSAGE"),
    "head_stats": ("STATISTIK", "STATISTICS"),
    "head_sysinfo": ("SYSTEMINFORMATION", "SYSTEM INFORMATION"),
    "head_timebank": ("ZEITBANK", "TIME BANK"),
    "head_help": ("HANDBUCH", "MANUAL"),
    "head_gallery": ("ANSI-GALERIE", "ANSI GALLERY"),
    "head_sysop": ("SYSOP-BEREICH", "SYSOP AREA"),
    "head_chat": ("CHAT", "CHAT"),
    "head_doors": ("TÜREN & SPIELE", "DOORS & GAMES"),
    "head_ranks": ("RÄNGE & STUFEN", "RANKS & LEVELS"),
    "head_scan": ("NEUE NACHRICHTEN", "NEW MESSAGES"),
}
GEHIRN: Dict[str, Tuple[str, str]] = {
    "head_toplists": ("RUHMESHALLE", "HALL OF FAME"),
    "head_who": ("LEBENDE KÖPFE", "LIVING MINDS"),
    "head_callers": ("LETZTE PATIENTEN", "LAST PATIENTS"),
    "head_userlist": ("PATIENTENLISTE", "PATIENT LIST"),
    "head_oneliners": ("KRITZELWAND", "SCRIBBLE WALL"),
    "head_poll": ("STIMMEN", "VOICES"),
    "head_profile": ("MEINE AKTE", "MY FILE"),
    "head_nodelist": ("NERVENNETZ", "NERVE NET"),
    "head_mail": ("BRIEFKASTEN", "MAILBOX"),
    "head_read": ("ABGEFANGENE GEDANKEN", "INTERCEPTED THOUGHTS"),
    "head_stats": ("OBDUKTION", "AUTOPSY"),
    "head_sysinfo": ("VITALWERTE", "VITAL SIGNS"),
    "head_timebank": ("BLUTBANK", "BLOOD BANK"),
    "head_help": ("GEBRAUCHSANWEISUNG", "INSTRUCTION LEAFLET"),
    "head_gallery": ("GEMÄLDESAMMLUNG", "PAINTING GALLERY"),
    "head_sysop": ("CHEFARZT-VISITE", "CHIEF PHYSICIAN'S ROUNDS"),
    "head_chat": ("GEDANKENAUSTAUSCH", "MIND MELD"),
    "head_doors": ("SPIELWIESE", "PLAYGROUND"),
    "head_ranks": ("GRAD DER ERKRANKUNG", "DEGREE OF ILLNESS"),
    "head_scan": ("NEUE BEFUNDE", "NEW FINDINGS"),
}


def head(title: str) -> str:
    spaced = " ".join(title)
    return "|01%s\n|08░▒▓ |15%s |08▓▒░\n" % ("▀" * W, spaced)


def read_head(title: str) -> str:
    """Kopf beim Lesen einer Nachricht: Briefumschlag, drei Zeilen."""
    spaced = " ".join(title)
    return ("|03▄▄▄▄▄▄▄▄▄▄▄▄▄ |01%s\n" % ("▄" * (W - 14)) +
            "|03█|11▀▀▄▄   ▄▄▀▀|03█ |09░▒▓█ |15%s |09█▓▒░\n" % spaced +
            "|03█▄▄▄▄|11▀▀▀|03▄▄▄▄█ |01%s\n" % ("▀" * (W - 14)))


def read_head_gehirn(title: str) -> str:
    """Dasselbe für das Theme gehirn: ein kleines Gehirn mit Blutspur."""
    spaced = " ".join(title)
    return ("|12  ▄▓█▓▄▓█▓▄  |04%s\n" % ("▄" * (W - 14)) +
            "|12▐█|04▒▓|12█|04▐|12█|04▓▒|12█▓▌ |08░▒▓ |15%s |08▓▒░\n" % spaced +
            "|04 ▀▓█▀▐▌▀█▓▀  |04▀▀▀█▀▀▀▀▀▀▀▀▀▀▀▀▀▀█▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀█▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀\n")


def write(folder: Path, pages: Dict[str, Tuple[str, str]], make=head, read=read_head) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, (de, en) in pages.items():
        for lang, title in (("de", de), ("en", en)):
            (folder / ("%s.%s.ans" % (name, lang))).write_text((read if name == "head_read" else make)(title), encoding="utf-8")


if __name__ == "__main__":
    write(ROOT / "phosphor" / "themes" / "default" / "screens", PAGES)
    print("geschrieben")
