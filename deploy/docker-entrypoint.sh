#!/bin/sh
set -e
if [ ! -f /data/config/bbs.json ]; then
  if [ -z "$PHOSPHOR_SYSOP_PASSWORD" ]; then
    echo "Erster Start: bitte PHOSPHOR_SYSOP_PASSWORD setzen." >&2
    exit 1
  fi
  python -m phosphor init --dir /data --sysop "${PHOSPHOR_SYSOP:-Sysop}" --name "${PHOSPHOR_NAME:-Phosphor BBS}"
fi
exec python -m phosphor run --dir /data
