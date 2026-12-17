#!/bin/sh
# Linux / Raspberry Pi: öffnet die Steuer-Oberfläche als eigenes Fenster (Browser, falls pywebview fehlt). Optional: ./phosphor-gui.sh /pfad/zur/instanz
cd "$(dirname "$0")" || exit 1
exec python3 -m phosphor app --dir "${1:-instance}"
