"""ANSI-Bausteine und Bilder von Spurlos (höchstens 79 Spalten)."""
from term import pad

RESET = "\x1b[0m"
GREY, DARK, RED, GREEN, AMBER, CYAN, WHITE, ORANGE = (
    "\x1b[0;37m", "\x1b[1;30m", "\x1b[1;31m", "\x1b[1;32m", "\x1b[1;33m", "\x1b[0;36m", "\x1b[1;37m", "\x1b[0;33m")
CLEAR = "\x1b[2J\x1b[H"
HOME = "\x1b[H"
EOL = "\x1b[K"

WIDTH = 78


def bar(value, total, width=10, color=GREEN):
    total = max(1, total)
    full = max(0, min(width, int(round(width * value / float(total)))))
    return color + "▓" * full + DARK + "░" * (width - full) + RESET


def box(title, lines, width=WIDTH, color=CYAN):
    """Rahmen mit Titel; jede Zeile wird auf `width` aufgefüllt."""
    inner = width - 2
    head = "─ %s " % title if title else ""
    out = [color + "┌" + head + "─" * (inner - len(head)) + "┐" + RESET]
    for line in lines:
        out.append(color + "│" + RESET + pad(line, inner) + color + "│" + RESET)
    out.append(color + "└" + "─" * inner + "┘" + RESET)
    return out


TITLE = [
    DARK + "  ░ ░░  ░ ░░  ░  ░░ ░  ░ ░░  ░ ░  ░░  ░ ░░ ░  ░ ░░  ░ ░  ░░ ░  ░  ░░ ░ ░░  ░ " + RESET,
    ORANGE + "     █▀▀ █▀█ █ █ █▀█ █   █▀█ █▀▀           ▄▄▄▄▄▄▄▄▄▄▄▄▄▄" + RESET,
    ORANGE + "     ▀▀█ █▀▀ █▄█ █▀▄ █▄▄ █▄█ ▄▄█           █ ▄▄▄▄▄▄▄▄▄▄ █" + RESET,
    DARK + "                                            █ █" + GREEN + ">_ ......." + DARK + "█ █" + RESET,
    DARK + "   keine Spur. kein Name. kein Beweis.      █ █" + GREEN + "   ░░▒▒▓▓" + DARK + " █ █" + RESET,
    DARK + "   no trace. no name. no proof.             █ ▀▀▀▀▀▀▀▀▀▀ █" + RESET,
    DARK + "                                            ▀▀▀▀▀▀▀▀▀▀▀▀▀▀" + RESET,
]

BUSTED = [RED + l + RESET for l in (
    "   ▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄",
    "   █▓▒░ ▄▀▄ ▀█▀ █▄ █ ▀█▀ ▄▀▄ ░▒▓█  ▓▒░ ▒▓▒ ░▒▓█",
    "   ▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀")]

CLEAN = [GREEN + l + RESET for l in (
    "   ░░▒▒▓▓██  ▄▄▄▄▄▄▄▄▄▄▄▄▄  ██▓▓▒▒░░",
    "   ░░▒▒▓▓██  █ ·  ·  ·  · █  ██▓▓▒▒░░",
    "   ░░▒▒▓▓██  ▀▀▀▀▀▀▀▀▀▀▀▀▀  ██▓▓▒▒░░")]

BAR = [AMBER + l + RESET for l in (
    "        ____       ____       ____",
    "       |    |)    |    |)    |    |)",
    "       |~~~~|     |~~~~|     |~~~~|",
    "   ════╧════╧═════╧════╧═════╧════╧════")]


def rain(frame, width=74, rows=2):
    """Regentropfen für das Titelbild (Bild `frame` einer kurzen Animation)."""
    out = []
    for r in range(rows):
        row = [" "] * width
        for x in range((frame * 3 + r * 2) % 5, width, 5):
            row[x] = "'" if (x + frame + r) % 3 else "."
        out.append(DARK + "".join(row) + RESET)
    return out


def rig(total, maximum, width=22):
    """Kleines Rechnerbild; die Füllung zeigt die Summe aller Stufen."""
    full = max(0, min(width - 4, int(round((width - 4) * total / float(max(1, maximum))))))
    inner = GREEN + "▓" * full + DARK + "░" * (width - 4 - full)
    return [ORANGE + " ." + "-" * (width - 2) + "." + RESET,
            ORANGE + " | " + inner + ORANGE + " |" + RESET,
            ORANGE + " '" + "-" * (width - 2) + "'" + RESET]


def region_cell(name, servers, status, event, color, width=22):
    """Ein Feld der Netzkarte (5 Zeilen, `width` Zeichen)."""
    inner = width - 2
    def row(text, col=GREY):
        return color + "│" + RESET + col + text[:inner].ljust(inner) + RESET + color + "│" + RESET
    return [color + "┌" + "─" * inner + "┐" + RESET,
            row(" " + name, WHITE), row(" " + servers), row(" " + status, GREEN if status.startswith("●") else DARK),
            row(" " + event, AMBER),
            color + "└" + "─" * inner + "┘" + RESET]


EPILOG_SAVED = [AMBER + l + RESET for l in (
    r"            .  *  .      *    .        .   *     .",
    r"        .      ___      .       ___       .",
    r"            __|   |__       __|   |__      *",
    r"         ___|  _ _  |_____|  _ _  |___",
    r"        |___|_| | |_|_____|_| | |_|___|",
    r"   ═══════ das Netz leuchtet wieder ═══════")]

EPILOG_SHUTDOWN = [RED + l + RESET for l in (
    r"      ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░",
    r"      ░░  ___   ___   ___   ___   ___   ░░░░",
    r"      ░░ |   | |   | |   | |   | |   |  ░░░░",
    r"      ░░ |___| |___| |___| |___| |___|  ░░░░",
    r"      ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░",
    r"   ═══════ der Strom ist abgestellt ═══════")]

RAID = [RED + l + RESET for l in (
    "  ▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄",
    "  █▓▒░  R A Z Z I A   /   R A I D  ░▒▓█",
    "  ▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀")]
