"""Erzeugt die Feiertagsbilder (`holiday_<name>.<sprache>.ans`) aus gezeichneten Pixeln (Halbblöcke, 78 x 28).

    python3 tools/holiday_art.py            schreibt die Bilder des Standard-Themes
Das Gehirn-Theme ruft `write` aus tools/ansi_gehirn.py mit eigenen Titeln auf.
"""
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
W, H = 78, 28                               # Pixel; je zwei Zeilen ergeben eine Textzeile
BLUE, GREEN, CYAN, RED, MAGENTA, BROWN, GRAY, DGRAY = 1, 2, 3, 4, 5, 6, 7, 8
LBLUE, LGREEN, LCYAN, LRED, LMAGENTA, YELLOW, WHITE = 9, 10, 11, 12, 13, 14, 15


class Canvas:
    def __init__(self):
        self.px = [[0] * W for _ in range(H)]

    def dot(self, x, y, c):
        x, y = int(round(x)), int(round(y))
        if 0 <= x < W and 0 <= y < H:
            self.px[y][x] = c

    def rect(self, x0, y0, x1, y1, c):
        for y in range(int(y0), int(y1) + 1):
            for x in range(int(x0), int(x1) + 1):
                self.dot(x, y, c)

    def ellipse(self, cx, cy, rx, ry, c, paint=None):
        for y in range(H):
            for x in range(W):
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0:
                    self.px[y][x] = paint(x, y) if paint else c

    def line(self, x0, y0, x1, y1, c):
        n = int(max(abs(x1 - x0), abs(y1 - y0))) or 1
        for i in range(n + 1):
            self.dot(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n, c)

    def triangle(self, cx, top, bottom, half, c):
        for y in range(top, bottom + 1):
            w = half * (y - top) / max(1, bottom - top)
            for x in range(int(round(cx - w)), int(round(cx + w)) + 1):
                self.dot(x, y, c)

    def stars(self, seed, n, colors=(WHITE, GRAY, DGRAY), height=H):
        rnd = random.Random(seed)
        for _ in range(n):
            x, y = rnd.randrange(W), rnd.randrange(height)
            if not self.px[y][x]:
                self.px[y][x] = rnd.choice(colors)

    def burst(self, cx, cy, r, c, tip=WHITE, rays=12):
        for i in range(rays):
            a = 2 * math.pi * i / rays
            for d in range(2, r + 1):
                self.dot(cx + math.cos(a) * d * 1.3, cy + math.sin(a) * d, c)
            self.dot(cx + math.cos(a) * (r + 2) * 1.3, cy + math.sin(a) * (r + 2), tip)
        self.dot(cx, cy, tip)

    def render(self):
        out = []
        for y in range(0, H, 2):
            line, cur = "", None
            for x in range(W):
                top, bot = self.px[y][x], self.px[y + 1][x]
                if not top and not bot:
                    ch, fg, bg = " ", None, 0
                elif top == bot:
                    ch, fg, bg = "█", top, 0
                elif not bot:
                    ch, fg, bg = "▀", top, 0
                elif not top:
                    ch, fg, bg = "▄", bot, 0
                elif bot < 8:
                    ch, fg, bg = "▀", top, bot
                elif top < 8:
                    ch, fg, bg = "▄", bot, top
                else:
                    ch, fg, bg = "█", top, 0                      # zwei helle Farben: die obere gewinnt
                key = (fg if fg is not None else (cur[0] if cur else 7), bg)
                if key != cur:
                    if cur is None or key[1] != cur[1]:
                        line += "|%02d" % (16 + key[1])
                    if cur is None or key[0] != cur[0]:
                        line += "|%02d" % key[0]
                    cur = key
                line += ch
            out.append((line + "|16").rstrip())
        return out


def newyear(c):
    c.stars(1, 60)
    c.burst(14, 9, 7, YELLOW)
    c.burst(62, 8, 6, LMAGENTA)
    for gx in (30, 46):                                            # zwei Sektgläser
        c.triangle(gx, 10, 10, 6, WHITE)
        for y in range(10, 19):
            half = 6 - (y - 10) * 0.65
            c.rect(gx - half, y, gx + half, y, YELLOW if y > 11 else WHITE)
        c.rect(gx, 19, gx, 25, GRAY)
        c.rect(gx - 4, 26, gx + 4, 26, WHITE)
    for x, y in ((37, 7), (39, 5), (38, 3), (41, 8), (35, 4)):
        c.dot(x, y, WHITE)


def silvester(c):
    c.stars(2, 40, (DGRAY, GRAY))
    c.burst(16, 7, 6, LRED, YELLOW)
    c.burst(40, 9, 8, LCYAN)
    c.burst(63, 6, 5, LGREEN)
    for x in (16, 40, 63):
        c.line(x, 17 if x != 40 else 19, x, 23, DGRAY)
    rnd = random.Random(7)
    x = 0
    while x < W:                                                   # Stadt
        w, h = rnd.randint(4, 8), rnd.randint(3, 8)
        c.rect(x, H - h, x + w - 1, H - 1, BLUE)
        for wy in range(H - h + 1, H - 1, 2):
            for wx in range(x + 1, x + w - 1, 2):
                if rnd.random() < 0.45:
                    c.dot(wx, wy, YELLOW)
        x += w + 1


def tree(c, cx, top, bottom, half):
    step = (bottom - top) // 3
    for i in range(3):
        c.triangle(cx, top + i * (step - 1), top + i * step + step, half * (i + 2) // 4, GREEN)
    c.rect(cx - 2, bottom + 1, cx + 2, bottom + 3, BROWN)


def xmas(c):
    c.stars(3, 90, (WHITE, GRAY))
    tree(c, 39, 3, 23, 22)
    for x, y, col in ((39, 8, LRED), (35, 12, YELLOW), (44, 13, LCYAN), (32, 17, LMAGENTA), (41, 17, LRED), (48, 19, YELLOW),
                      (28, 21, LCYAN), (37, 22, YELLOW), (46, 23, LMAGENTA), (52, 22, LRED)):
        c.rect(x, y, x + 1, y + 1, col)
    c.burst(39, 2, 2, YELLOW, YELLOW, 8)
    for x0, col, band in ((12, RED, YELLOW), (60, BLUE, WHITE)):   # Geschenke
        c.rect(x0, 20, x0 + 9, 26, col)
        c.rect(x0 + 4, 20, x0 + 5, 26, band)
        c.rect(x0, 22, x0 + 9, 22, band)
        c.line(x0 + 4, 19, x0 + 2, 17, band)
        c.line(x0 + 5, 19, x0 + 7, 17, band)
    c.rect(0, 27, W - 1, 27, WHITE)


def candle(c, x, base, height, lit, body=RED):
    c.rect(x - 2, base - height, x + 2, base, body)
    c.rect(x, base - height - 2, x, base - height - 1, GRAY)
    if lit:
        c.ellipse(x, base - height - 5, 2.2, 3.2, YELLOW)
        c.rect(x, base - height - 5, x, base - height - 3, WHITE)


def xmaseve(c):
    c.stars(4, 110, (WHITE, GRAY, DGRAY), 20)
    c.burst(62, 6, 4, YELLOW, WHITE, 8)                            # Stern von Betlehem
    c.line(60, 9, 48, 17, DGRAY)
    candle(c, 14, 24, 9, True)
    tree(c, 36, 8, 22, 12)
    c.rect(52, 18, 68, 24, BROWN)                                  # Stall
    c.triangle(60, 12, 17, 11, RED)
    c.rect(57, 20, 63, 24, YELLOW)
    c.rect(0, 26, W - 1, 27, WHITE)


def advent(c, lit):
    c.stars(5, 40, (DGRAY, GRAY), 10)
    for i in range(220):                                           # Kranz
        a = 2 * math.pi * i / 220
        c.ellipse(39 + math.cos(a) * 28, 21 + math.sin(a) * 4, 3, 2, GREEN if i % 7 else LGREEN)
    for i, x in enumerate((19, 33, 45, 59)):
        candle(c, x, 20 if i in (0, 3) else 23, 9, i < lit)
    for x, y in ((14, 22), (27, 25), (39, 25), (52, 25), (64, 22)):
        c.rect(x, y, x + 1, y + 1, LRED)


def nicholas(c):
    c.stars(6, 80, (WHITE, GRAY))
    c.rect(29, 6, 45, 21, RED)                                     # Stiefel
    c.rect(29, 18, 54, 25, RED)
    c.ellipse(54, 21.5, 5, 3.8, RED)
    c.rect(29, 26, 58, 26, DGRAY)
    c.rect(27, 3, 47, 7, WHITE)
    for x, col in ((31, BROWN), (36, YELLOW), (41, BROWN)):
        c.ellipse(x, 2, 2.6, 2.4, col)
    c.line(44, 3, 49, 0, LRED)
    for x, y in ((14, 24), (19, 25), (64, 24), (69, 25), (17, 23)):
        c.ellipse(x, y, 2.4, 2, BROWN if x % 2 else LRED)


def valentine(c):
    def heart(cx, cy, s, col, shine):
        for y in range(H):
            for x in range(W):
                u, v = (x - cx) / (s * 1.25), (cy - y) / s
                if (u * u + v * v - 1) ** 3 - u * u * v ** 3 <= 0:
                    c.px[y][x] = col
        c.ellipse(cx - s * 0.6, cy - s * 0.45, s * 0.18, s * 0.14, shine)
    heart(39, 13, 11, LRED, WHITE)
    heart(11, 9, 5, RED, LRED)
    heart(66, 18, 6, LMAGENTA, WHITE)
    c.stars(8, 30, (LRED, RED, LMAGENTA))


def easter(c):
    c.ellipse(68, 4, 5, 3.6, YELLOW)
    def egg(cx, cy, base, stripe):
        c.ellipse(cx, cy, 8, 10, base, lambda x, y: stripe if (y - int(cy)) % 5 == 0 or ((x + y) % 9 == 0) else base)
    egg(17, 16, LRED, YELLOW)
    egg(39, 13, LCYAN, WHITE)
    egg(60, 17, LMAGENTA, LGREEN)
    rnd = random.Random(9)
    for x in range(W):
        for y in range(H - rnd.randint(2, 5), H):
            c.dot(x, y, LGREEN if (x % 3 == 0) else GREEN)
    for x, col in ((5, YELLOW), (29, WHITE), (50, YELLOW), (73, LMAGENTA)):
        c.rect(x, 22, x + 1, 23, col)


def mayday(c):
    c.ellipse(10, 5, 6, 4, YELLOW)
    for y in range(3, 26):                                         # Maibaum, rot-weiß
        c.rect(38, y, 40, y, WHITE if (y // 3) % 2 else RED)
    c.ellipse(39, 5, 11, 2.6, GREEN)
    c.ellipse(39, 11, 14, 2.6, GREEN)
    for x0, col in ((28, LRED), (33, YELLOW), (46, LCYAN), (51, LMAGENTA)):
        c.line(x0, 12, x0 - 2 if x0 < 39 else x0 + 2, 19, col)
    c.rect(0, 26, W - 1, 27, GREEN)
    for x, col in ((8, LRED), (18, YELLOW), (60, WHITE), (70, LMAGENTA)):
        c.rect(x, 24, x + 1, 25, col)
        c.dot(x, 26, LGREEN)


def ascension(c):
    for i in range(14):
        a = math.pi + math.pi * i / 13
        c.line(39, 16, 39 + math.cos(a) * 36, 16 + math.sin(a) * 15, YELLOW)
    c.ellipse(39, 15, 9, 7, YELLOW)
    c.ellipse(39, 15, 5, 4, WHITE)
    for cx, cy, r in ((12, 22, 10), (27, 24, 12), (50, 24, 13), (68, 22, 11), (39, 26, 14)):
        c.ellipse(cx, cy, r, r * 0.45, WHITE)
        c.ellipse(cx + 2, cy + 2, r * 0.7, r * 0.3, GRAY)


def whitsun(c):
    c.stars(10, 40, (YELLOW, LRED), 16)
    for cx, col in ((39, WHITE),):                                 # Taube
        c.ellipse(cx, 14, 10, 4, col)
        c.ellipse(cx + 11, 11, 3.5, 3, col)
        c.line(cx + 14, 11, cx + 17, 12, YELLOW)
        for i in range(9):
            c.line(cx - 3 + i, 12, cx - 20 + i * 2, 1 + i // 2, col)
            c.line(cx - 8, 15, cx - 24, 17 + i // 2, col)
        c.dot(cx + 12, 10, BLUE)
    for x in (12, 26, 52, 66):                                     # Flammen
        c.ellipse(x, 23, 2.6, 4, LRED)
        c.ellipse(x, 24, 1.4, 2.4, YELLOW)


def unity(c):
    for y0, col in ((5, DGRAY), (11, LRED), (17, YELLOW)):
        for x in range(12, 67):
            off = int(round(math.sin(x / 7.0) * 1.6))
            c.rect(x, y0 + off, x, y0 + off + 5, col)
    c.rect(9, 3, 11, 27, GRAY)
    c.ellipse(10, 2, 2, 1.6, YELLOW)


def halloween(c):
    c.stars(11, 50, (DGRAY, GRAY))
    c.ellipse(66, 6, 7, 5.5, YELLOW)
    c.ellipse(63, 5, 6, 4.8, 0)
    for dx, r in ((-12, 9), (12, 9), (-5, 11), (5, 11), (0, 12)):
        c.ellipse(36 + dx, 17, r, 9.5, BROWN, lambda x, y: BROWN if x % 8 else RED)
    c.rect(34, 4, 37, 8, GREEN)
    for ex in (28, 44):
        c.triangle(ex, 12, 16, 4, YELLOW)
    c.triangle(36, 17, 19, 2, YELLOW)
    for i, x in enumerate(range(24, 49)):
        c.rect(x, 21 + (1 if i % 6 < 3 else 0), x, 23 + (1 if i % 6 < 3 else 0), YELLOW)
    for x, y in ((9, 6), (16, 10)):                                # Fledermäuse
        c.line(x - 5, y - 2, x, y, MAGENTA)
        c.line(x, y, x + 5, y - 2, MAGENTA)
        c.ellipse(x, y + 1, 1.5, 1.5, MAGENTA)


PICTURES = {"newyear": newyear, "valentine": valentine, "easter": easter, "mayday": mayday, "ascension": ascension,
            "whitsun": whitsun, "unity": unity, "halloween": halloween, "nicholas": nicholas, "xmaseve": xmaseve, "xmas": xmas,
            "silvester": silvester, "advent1": lambda c: advent(c, 1), "advent2": lambda c: advent(c, 2),
            "advent3": lambda c: advent(c, 3), "advent4": lambda c: advent(c, 4)}

# Name -> (deutscher Titel, englischer Titel)
TITLES = {"newyear": ("FROHES NEUES JAHR", "HAPPY NEW YEAR"), "valentine": ("VALENTINSTAG", "VALENTINE'S DAY"),
          "easter": ("FROHE OSTERN", "HAPPY EASTER"), "mayday": ("SCHÖNEN ERSTEN MAI", "HAPPY MAY DAY"),
          "ascension": ("CHRISTI HIMMELFAHRT", "ASCENSION DAY"), "whitsun": ("FROHE PFINGSTEN", "HAPPY WHITSUN"),
          "unity": ("TAG DER DEUTSCHEN EINHEIT", "GERMAN UNITY DAY"), "halloween": ("HAPPY HALLOWEEN", "HAPPY HALLOWEEN"),
          "nicholas": ("NIKOLAUSTAG", "SAINT NICHOLAS DAY"), "xmaseve": ("HEILIGABEND", "CHRISTMAS EVE"),
          "xmas": ("FROHE WEIHNACHTEN", "MERRY CHRISTMAS"), "silvester": ("GUTEN RUTSCH", "NEW YEAR'S EVE"),
          "advent1": ("ERSTER ADVENT", "FIRST SUNDAY OF ADVENT"), "advent2": ("ZWEITER ADVENT", "SECOND SUNDAY OF ADVENT"),
          "advent3": ("DRITTER ADVENT", "THIRD SUNDAY OF ADVENT"), "advent4": ("VIERTER ADVENT", "FOURTH SUNDAY OF ADVENT")}


def title_line(text):
    spaced = "   ".join(" ".join(word) for word in text.split())
    if len(spaced) > W - 10:
        spaced = text
    body = "░▒▓ " + spaced + " ▓▒░"
    return " " * ((W - len(body)) // 2) + "|08░▒▓ |15" + spaced + " |08▓▒░"


def write(folder: Path, titles=TITLES, edge: str = "") -> None:
    """`edge` ist eine zusätzliche Kopfzeile (beim Gehirn die rote Blutkante)."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, paint in PICTURES.items():
        canvas = Canvas()
        paint(canvas)
        rows = canvas.render()
        for lang, title in zip(("de", "en"), titles[name]):
            lines = ([edge] if edge else []) + rows + [title_line(title)]
            (folder / ("holiday_%s.%s.ans" % (name, lang))).write_text("\n".join(lines) + "|07\n", encoding="utf-8")


if __name__ == "__main__":
    write(ROOT / "phosphor" / "themes" / "default" / "screens")
    print("geschrieben")
