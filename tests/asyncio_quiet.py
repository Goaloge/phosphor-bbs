"""Schützt den Testlauf vor einem CPython-3.9-Fehler im asyncio-Debug-Modus.

IsolatedAsyncioTestCase schaltet den Debug-Modus der Ereignisschleife ein. Dauert ein Callback länger als 0,1 s,
schreibt asyncio „Executing … took …“ und bildet dafür ``repr()`` der Callbacks samt ihrer Futures. Bei verschachtelten
Futures rekursiert das unendlich, und Python bricht den ganzen Lauf mit SIGABRT ab (``Cannot recover from stack
overflow``). Das passiert nur unter Last und nur im Debug-Modus. Die BBS selbst läuft nie so. Die Tests brauchen
die Meldung nicht, daher wird sie ohne ``repr()`` ausgegeben.
"""
import asyncio.base_events as _base_events

from phosphor import holidays as _holidays

_holidays.for_login = lambda date, extra=(): []      # sonst käme an Feiertagen in jedem Login-Test ein Bild dazu

if hasattr(_base_events, "_format_handle"):
    _base_events._format_handle = lambda handle: "<callback>"
