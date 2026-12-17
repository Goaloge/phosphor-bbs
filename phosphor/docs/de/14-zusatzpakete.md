# Zusatzpakete: SSH und ZModem

Phosphor läuft ohne weitere Pakete. Zwei Funktionen brauchen etwas Zusätzliches:

| Paket | wofür | ohne das Paket |
|---|---|---|
| `asyncssh` | Anrufen über SSH | Telnet (auch mit TLS) und Web gehen weiter |
| `lrzsz` (`sz`, `rz`) | Dateiübertragung mit ZModem | Xmodem und Ymodem sind eingebaut und gehen immer |

## Installieren auf dem Mac
1. Im Finder den Phosphor-Ordner öffnen.
2. **`Zusatzpakete installieren.command`** doppelklicken. Ein Terminalfenster geht auf.
3. Die Fragen beantworten: `j` = ja, Enter = nein.
4. BBS neu starten.

Verweigert macOS das Öffnen („nicht verifizierter Entwickler“), klicke mit der rechten Maustaste auf die Datei und wähle **Öffnen**.

## Was das Skript fragt
- **asyncssh:** wird aus dem Python-Paketverzeichnis PyPI nur für dein Benutzerkonto geladen, ohne Passwort.
- **Homebrew:** nur wenn es fehlt. Sein offizielles Installationsprogramm kommt aus dem Internet und verlangt dein Admin-Passwort. Du tippst es selbst ins Terminal; die Zeichen werden nicht angezeigt. Das dauert einige Minuten.
- **lrzsz:** wird danach mit Homebrew installiert.

Am Ende steht, was bereit ist. Du kannst das Skript beliebig oft starten, Vorhandenes wird nicht erneut installiert.

## Linux und Raspberry Pi
```
bash "Zusatzpakete installieren.command"
```
`lrzsz` wird dort mit `apt-get` installiert und fragt nach deinem `sudo`-Passwort. Ohne `apt-get` nimmst du die Paketverwaltung deines Systems. Unter Windows gibt es das Skript nicht.

## Danach einschalten
- **SSH:** Oberfläche → Einstellungen → `ssh_port` setzen, zum Beispiel `2222`, und neu starten. `0` heißt aus.
- **ZModem:** nichts einzustellen, es steht Anrufern nach dem Neustart zur Wahl.

## Wenn es nicht klappt
| Zeichen | Abhilfe |
|---|---|
| „python3 nicht gefunden“ | Python 3.9 oder neuer installieren |
| pip meldet „externally-managed-environment“ | das System verbietet Installationen mit pip; nimm dort das Paket `python3-asyncssh` |
| Homebrew wurde nicht installiert | Meldung im Fenster lesen, Anleitung auf brew.sh |
| ZModem fehlt trotz Installation | BBS neu starten; `sz` und `rz` müssen im Suchpfad oder in den Homebrew-Ordnern liegen |

## Stand der Prüfung
Probegelaufen ist das Skript auf dem Mac ohne Installation. Die Installation von Homebrew und `lrzsz` und der Linux-Teil sind noch nicht ausprobiert.
