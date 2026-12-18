#!/bin/sh
# Linux / Raspberry Pi: richtet Phosphor BBS ein (BBS anlegen, Zusatzpakete, Verknüpfung, Start beim Hochfahren).
cd "$(dirname "$0")" || exit 1
exec python3 -m phosphor setup "$@"
