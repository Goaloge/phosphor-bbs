"""AreaFix-Statuszeilen („TAG ..... already linked“) sind keine Bretterbeschreibung."""
from types import SimpleNamespace as N

from phosphor import ftn

cls = next(c for c in vars(ftn).values() if isinstance(c, type) and "learn_descriptions" in vars(c))
set_to = []
m = N(_auto_desc={"m": {}, "f": {}}, _auto_dirty=False, _STATUS_TEXT=cls._STATUS_TEXT,
      _set_desc=lambda kind, tag, text: set_to.append(text))
for bad in ("..........  already linked", "added", "Not found.", "........"):
    cls.learn_descriptions(m, "m", "fsx_gen", bad)
assert not set_to and not m._auto_desc["m"]
cls.learn_descriptions(m, "m", "fsx_gen", "...... General Chat")
cls.learn_descriptions(m, "m", "fsx_gen", "General Chat")          # bekannt: trotzdem erneut eintragen
assert set_to == ["General Chat", "General Chat"]
assert cls._is_default_desc(N(_STATUS_TEXT=cls._STATUS_TEXT), "m", "X", "......  already linked")
print("PHASE 172 OK")
