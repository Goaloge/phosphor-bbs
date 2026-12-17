#!/usr/bin/env bash
# Alle Tests mit einem oder mehreren Python-Interpretern gleichzeitig laufen lassen.
#
#   tools/test_all.sh                      # mit python3
#   tools/test_all.sh python3 /pfad/zu/venv/bin/python   # mehrere Interpreter parallel
#   tools/test_all.sh -f phase29           # nur Testdateien, deren Name das Wort enthält (test_*phase29*.py)
#
# Jeder Lauf bekommt eine eigene Log-Datei (Ordner wird am Ende genannt). Exit 0 nur, wenn alle Läufe bestehen.
# Mit LRZSZ_DIR=/ordner/mit/lsz laufen auch die Zmodem-Tests.
set -u
cd "$(dirname "$0")/.."

pattern="test*.py"
if [ "${1:-}" = "-f" ]; then
    [ -n "${2:-}" ] || { echo "Nach -f fehlt ein Name." >&2; exit 2; }
    pattern="test*$2*.py"
    shift 2
fi
pys=("$@")
[ ${#pys[@]} -gt 0 ] || pys=(python3)

logs=$(mktemp -d "${TMPDIR:-/tmp}/phosphor-tests.XXXXXX")
pids=()
names=()
i=0
for py in "${pys[@]}"; do
    i=$((i + 1))
    log="$logs/lauf$i.log"
    names+=("$py")
    ( timeout 900 "$py" -W ignore -m unittest discover -s tests -p "$pattern" > "$log" 2>&1 ) &
    pids+=($!)
done

trap 'kill "${pids[@]}" 2>/dev/null; exit 130' INT TERM

fail=0
for n in "${!pids[@]}"; do
    wait "${pids[$n]}"; code=$?
    log="$logs/lauf$((n + 1)).log"
    echo "== ${names[$n]}  (Exit $code)"
    grep -E "^(Ran|OK|FAILED)|^(ERROR|FAIL):|Fatal Python" "$log" | sed 's/^/   /'
    if [ "$code" -ne 0 ] && [ ${#pys[@]} -gt 1 ]; then
        # Läuft mehr als ein Lauf gleichzeitig, können einzelne zeitkritische Tests wackeln. Die durchgefallenen Tests
        # laufen deshalb einmal allein nach; nur was auch dann durchfällt, zählt als Fehler.
        ids=$(sed -E -n 's/^(ERROR|FAIL): ([A-Za-z0-9_]+) \((.*)\)$/\3.\2/p' "$log")
        if [ -n "$ids" ] && ! grep -q "Fatal Python" "$log"; then
            echo "   Wiederholung der durchgefallenen Tests, einzeln und nacheinander:"
            # shellcheck disable=SC2086
            if (cd tests && timeout 600 "${names[$n]}" -W ignore -m unittest $ids > "$logs/nach$((n + 1)).log" 2>&1); then
                echo "   -> bestanden (wackelt nur bei gleichzeitigen Läufen):"
                echo "$ids" | sed 's/^/      /'
                code=0
            else
                echo "   -> auch allein durchgefallen:"
                grep -E "^(ERROR|FAIL):" "$logs/nach$((n + 1)).log" | sed 's/^/      /'
            fi
        fi
    fi
    [ "$code" -eq 0 ] || fail=1
done
echo "Logs: $logs"
exit $fail
