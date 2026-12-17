#!/bin/bash
# Doppelklick (macOS): öffnet die Steuer-Oberfläche als eigene App (beim ersten Mal wird Phosphor.app gebaut).
cd "$(dirname "$0")" || exit 1
PY=python3
command -v "$PY" >/dev/null 2>&1 || { echo "python3 nicht gefunden. Bitte Python 3.9 oder neuer installieren."; read -r -p "Enter zum Schließen"; exit 1; }
"$PY" -m phosphor app --dir instance
