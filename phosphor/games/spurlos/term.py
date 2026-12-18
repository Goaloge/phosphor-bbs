"""Zeichenweise Ein-/Ausgabe (wie bei Funkstille): Lesefaden, Zeitablauf, ANSI-Filter, Zeichensatz."""
import codecs
import os
import queue
import re
import sys
import threading

ANSI_SEQ = re.compile(r"\x1b(\[[0-?]*[ -/]*[@-~]|O.)")
ASCII_MAP = str.maketrans({
    "ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss", "█": "#", "▀": "\"", "▄": "_",
    "░": ".", "▒": ":", "▓": "%", "·": "-", "─": "-", "│": "|", "┌": "+", "┐": "+", "└": "+", "┘": "+",
    "├": "+", "┤": "+", "┬": "+", "┴": "+", "┼": "+", "═": "=", "║": "|", "▶": ">", "◀": "<", "●": "o",
    "○": "o", "►": ">", "■": "#", "▲": "^", "╧": "=", "╤": "=", "╔": "+", "╗": "+", "╚": "+", "╝": "+",
    "–": "-", "—": "-", "„": "\"", "“": "\"", "”": "\"", "…": "...", "´": "'", "‘": "'", "’": "'", "é": "e"})


class Quit(Exception):
    pass


def vis(text):
    """Sichtbare Länge ohne ANSI-Folgen."""
    return len(ANSI_SEQ.sub("", text))


def pad(text, width):
    return text + " " * max(0, width - vis(text))


def clip(text, width):
    """Auf sichtbare Breite kürzen (ANSI bleibt erhalten)."""
    out, count, pos = [], 0, 0
    for m in ANSI_SEQ.finditer(text):
        for ch in text[pos:m.start()]:
            if count < width:
                out.append(ch)
                count += 1
        out.append(m.group())
        pos = m.end()
    for ch in text[pos:]:
        if count < width:
            out.append(ch)
            count += 1
    return "".join(out)


class Terminal:
    ARROWS = {"A": "UP", "B": "DOWN", "C": "RIGHT", "D": "LEFT"}

    def __init__(self, encoding="utf8", ansi=True, read=None, write=None):
        self.ansi = ansi
        self.ascii = encoding == "ascii"
        self.idle = lambda: None
        self.tick = 3.0
        self._in = None
        self.decoder = codecs.getincrementaldecoder("cp437" if encoding == "cp437" else "utf-8")(errors="replace")
        self.queue = []
        self._read = read or (lambda: os.read(0, 1024))
        self._write = write or self._stdout

    @staticmethod
    def _stdout(data):
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()

    def send(self, text):
        if not self.ansi:
            text = ANSI_SEQ.sub("", text)
        if self.ascii:
            text = text.translate(ASCII_MAP)
        try:
            self._write(text.replace("\n", "\r\n").encode("utf-8", "replace"))
        except OSError:
            raise Quit()

    def _pump(self):
        while True:
            try:
                data = self._read()
            except OSError:
                data = b""
            self._in.put(data)
            if not data:
                return

    def key(self, timeout=None):
        """Nächste Taste; None, wenn `timeout` Sekunden nichts kam."""
        if self._in is None:
            self._in = queue.Queue()
            threading.Thread(target=self._pump, daemon=True).start()
        waited = 0.0
        while not self.queue:
            step = self.tick if timeout is None else min(self.tick, timeout - waited)
            try:
                data = self._in.get(timeout=max(0.01, step))
            except queue.Empty:
                self.idle()
                waited += step
                if timeout is not None and waited >= timeout:
                    return None
                continue
            if not data:
                self._in.put(data)
                raise Quit()
            self._split(self.decoder.decode(data))
        return self.queue.pop(0)

    def _split(self, text):
        pos = 0
        for m in ANSI_SEQ.finditer(text):
            self.queue.extend(c for c in text[pos:m.start()] if c not in "\x00\r")
            arrow = self.ARROWS.get(m.group()[-1])
            if arrow:
                self.queue.append(arrow)
            pos = m.end()
        self.queue.extend(c for c in text[pos:] if c not in "\x00\r")
