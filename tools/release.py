#!/usr/bin/env python3
"""Neue Version setzen: `python3 tools/release.py 0.3.0`. Ändert die Versionsnummer an beiden Stellen und legt den
Abschnitt in der Änderungsliste an; den Text dazu schreibst du selbst."""
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    if len(sys.argv) != 2 or not re.fullmatch(r"\d+\.\d+\.\d+", sys.argv[1]):
        print(__doc__)
        return 1
    new = sys.argv[1]
    init = ROOT / "phosphor" / "__init__.py"
    old = re.search(r'__version__ = "([^"]+)"', init.read_text(encoding="utf-8")).group(1)
    if tuple(map(int, new.split("."))) <= tuple(map(int, old.split("."))):
        print("Die neue Version muss höher sein als %s." % old)
        return 1
    for path, before, after in ((init, '__version__ = "%s"' % old, '__version__ = "%s"' % new),
                                (ROOT / "pyproject.toml", 'version = "%s"' % old, 'version = "%s"' % new)):
        path.write_text(path.read_text(encoding="utf-8").replace(before, after, 1), encoding="utf-8")
    logs = ROOT / "phosphor" / "docs"
    for lang, head in (("de", "# Änderungen nach Version\n"), ("en", "# Changes by version\n")):
        log = logs / lang / "CHANGELOG.md"
        log.write_text(log.read_text(encoding="utf-8").replace(
            head, head + "\n## %s (%s)\n- \n" % (new, time.strftime("%Y-%m-%d")), 1), encoding="utf-8")
    print("Version %s -> %s. Jetzt CHANGELOG.md in %s/de und /en ausfüllen." % (old, new, logs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
