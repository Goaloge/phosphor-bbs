#!/bin/bash
# Doppelklick (macOS) oder "bash 'Phosphor installieren.command'" (Linux): richtet Phosphor BBS ein
# (BBS anlegen, Zusatzpakete, Verknüpfung auf dem Desktop). Vor jedem Schritt wird gefragt.
cd "$(dirname "$0")" || exit 1
PY=python3
command -v "$PY" >/dev/null 2>&1 || { echo "python3 nicht gefunden. Bitte Python 3.9 oder neuer installieren (https://www.python.org)."; read -r -p "Enter zum Schließen"; exit 1; }
"$PY" -m phosphor setup
echo
read -r -p "Enter schließt das Fenster. " _
