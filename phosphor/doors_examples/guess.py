"""Beispiel-Door: Zahlenraten. Zeigt, wie ein Door die Drop-Datei DOOR.JSON liest und über stdin/stdout läuft.

Eigene Doors können in jeder Sprache geschrieben sein: Eingaben von stdin lesen, nach stdout schreiben.
"""
import json
import os
import random
import sys


def main() -> None:
    info = {}
    try:
        with open(os.path.join(os.environ.get("PHOSPHOR_DIR", "."), "DOOR.JSON"), encoding="utf-8") as fh:
            info = json.load(fh)
    except (OSError, ValueError):
        pass
    de = info.get("lang") == "de"
    name = info.get("handle", "Player")

    def out(text: str) -> None:
        sys.stdout.write(text.replace("\n", "\r\n"))
        sys.stdout.flush()

    def ask(prompt: str) -> str:
        out(prompt)
        line = sys.stdin.readline()
        return line.strip() if line else "q"

    out("\x1b[2J\x1b[H\x1b[1;36m=== %s ===\x1b[0m\n\n" % ("Zahlenraten" if de else "Number Guess"))
    out(("Hallo %s! Ich denke an eine Zahl von 1 bis 100. Du hast 7 Versuche.\n"
         if de else "Hello %s! I am thinking of a number from 1 to 100. You have 7 tries.\n") % name)
    secret = random.randint(1, 100)
    for attempt in range(1, 8):
        raw = ask("\n[%d/7] > " % attempt)
        if raw.lower() in ("q", "quit"):
            out("\n" + ("Abgebrochen.\n" if de else "Aborted.\n"))
            return
        if not raw.isdigit():
            out("\x1b[33m" + ("Bitte eine Zahl.\n" if de else "Please enter a number.\n") + "\x1b[0m")
            continue
        n = int(raw)
        if n == secret:
            out("\x1b[1;32m" + (("Richtig in %d Versuchen!\n" if de else "Correct in %d tries!\n") % attempt) + "\x1b[0m")
            return
        out(("Zu klein.\n" if n < secret else "Zu groß.\n") if de else ("Too low.\n" if n < secret else "Too high.\n"))
    out(("\nLeider verloren. Die Zahl war %d.\n" if de else "\nSorry, you lost. The number was %d.\n") % secret)


if __name__ == "__main__":
    main()
