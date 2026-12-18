#!/bin/sh
# Linux: öffnet die Steuer-Oberfläche einer BBS auf einem anderen Rechner (z. B. Raspberry Pi) per SSH-Tunnel.
cd "$(dirname "$0")" || exit 1
exec python3 -m phosphor remote "$@"
