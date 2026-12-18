#!/bin/bash
# Doppelklick (macOS) oder "bash 'Phosphor Pi verbinden.command'" (Linux): öffnet die Steuer-Oberfläche einer BBS
# auf einem anderen Rechner (z. B. Raspberry Pi) per SSH-Tunnel. Das SSH-Passwort gibst du selbst ein.
cd "$(dirname "$0")" || exit 1
python3 -m phosphor remote
read -r -p "Enter schließt das Fenster. " _
