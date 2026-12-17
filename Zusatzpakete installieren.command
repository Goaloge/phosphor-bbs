#!/bin/bash
# Doppelklick (macOS) oder "bash 'Zusatzpakete installieren.command'" (Linux):
# installiert, was Phosphor zusätzlich nutzen kann – asyncssh (SSH-Zugang), lrzsz (ZModem) und 7-Zip (Archive).
# Vor jeder Installation wird gefragt. Ein Passwort gibst du nur selbst im Terminal ein.
cd "$(dirname "$0")" || exit 1

ask()  { local a; read -r -p "$1 (j/N) " a; [[ "$a" == [jJyY]* ]]; }
ende() { echo; read -r -p "Enter schließt das Fenster. " _; exit "${1:-0}"; }
find_brew() { command -v brew || ls /opt/homebrew/bin/brew /usr/local/bin/brew 2>/dev/null | head -1; }
have_zmodem() {
    local d
    for d in $(echo "$PATH" | tr ':' ' ') /opt/homebrew/bin /usr/local/bin; do
        { [ -x "$d/sz" ] || [ -x "$d/lsz" ]; } && { [ -x "$d/rz" ] || [ -x "$d/lrz" ]; } && return 0
    done
    return 1
}

echo "Phosphor BBS – Zusatzpakete"
echo

PY=python3
command -v "$PY" >/dev/null 2>&1 || { echo "python3 nicht gefunden. Bitte zuerst Python 3.9 oder neuer installieren."; ende 1; }

echo "1) SSH-Zugang (asyncssh)"
if "$PY" -W ignore -c "import asyncssh" >/dev/null 2>&1; then
    echo "   ist schon installiert."
elif ask "   Aus dem Python-Paketverzeichnis (PyPI) für dein Benutzerkonto installieren?"; then
    "$PY" -m pip install --user "asyncssh>=2.14" || echo "   Das hat nicht geklappt, Meldung siehe oben."
else
    echo "   übersprungen."
fi

echo
echo "2) ZModem (lrzsz)"
if have_zmodem; then
    echo "   ist schon installiert."
elif [ "$(uname)" = "Darwin" ]; then
    BREW="$(find_brew)"
    if [ -z "$BREW" ]; then
        echo "   Dafür wird Homebrew gebraucht (https://brew.sh), es fehlt noch."
        echo "   Sein Installationsprogramm wird aus dem Internet geladen und fragt nach deinem Admin-Passwort."
        if ask "   Homebrew jetzt installieren?"; then
            INSTALLER="$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" \
                && /bin/bash -c "$INSTALLER"
            BREW="$(find_brew)"
            [ -z "$BREW" ] && echo "   Homebrew wurde nicht installiert."
        fi
    fi
    if [ -n "$BREW" ] && ask "   lrzsz mit Homebrew installieren?"; then
        "$BREW" install lrzsz || echo "   Das hat nicht geklappt, Meldung siehe oben."
    else
        echo "   übersprungen."
    fi
elif command -v apt-get >/dev/null 2>&1; then
    if ask "   lrzsz mit apt installieren (fragt nach deinem Passwort)?"; then
        sudo apt-get install -y lrzsz || echo "   Das hat nicht geklappt, Meldung siehe oben."
    else
        echo "   übersprungen."
    fi
else
    echo "   Bitte das Paket „lrzsz“ mit der Paketverwaltung deines Systems installieren."
fi

have_7zip() {
    local d
    for d in $(echo "$PATH" | tr ':' ' ') /opt/homebrew/bin /usr/local/bin; do
        { [ -x "$d/7zz" ] || [ -x "$d/7z" ]; } && return 0
    done
    return 1
}

echo
echo "3) 7-Zip (entpackt 7z, ARJ, LHA/LZH, RAR, CAB)"
if have_7zip; then
    echo "   ist schon installiert."
elif [ "$(uname)" = "Darwin" ]; then
    BREW="$(find_brew)"
    if [ -z "$BREW" ]; then
        echo "   Dafür wird Homebrew gebraucht (siehe Punkt 2), es fehlt noch."
    elif ask "   7-Zip mit Homebrew installieren?"; then
        "$BREW" install sevenzip || echo "   Das hat nicht geklappt, Meldung siehe oben."
    else
        echo "   übersprungen."
    fi
elif command -v apt-get >/dev/null 2>&1; then
    if ask "   7-Zip mit apt installieren (fragt nach deinem Passwort)?"; then
        sudo apt-get install -y 7zip || sudo apt-get install -y p7zip-full || echo "   Das hat nicht geklappt, Meldung siehe oben."
    else
        echo "   übersprungen."
    fi
else
    echo "   Bitte das Paket „7zip“ oder „p7zip“ mit der Paketverwaltung deines Systems installieren."
fi

echo
echo "Ergebnis:"
"$PY" -W ignore -c "import asyncssh" >/dev/null 2>&1 && echo "   SSH     bereit (Port in den Einstellungen setzen)" || echo "   SSH     fehlt"
have_zmodem && echo "   ZModem  bereit" || echo "   ZModem  fehlt (Xmodem und Ymodem gehen trotzdem)"
have_7zip && echo "   7-Zip   bereit" || echo "   7-Zip   fehlt (ZIP und TAR gehen trotzdem)"
echo
echo "Danach die BBS neu starten."
ende 0
