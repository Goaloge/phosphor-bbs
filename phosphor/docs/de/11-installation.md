# Installation und Start

## Schnellstart

```bash
python3 -m phosphor init      # legt ./instance an und fragt das Sysop-Passwort ab (Namen: --name "Meine Box" --sysop Chef)
python3 -m phosphor run       # startet auf Port 2323
```

Anrufen: `telnet localhost 2323` (oder SyncTERM/NetRunner/PuTTY im Telnet-Modus).
Neue Benutzer tippen beim Login `NEW` (bzw. `NEU`).

Windows: `py -m phosphor init` / `py -m phosphor run`.

`init` ändert eine schon eingerichtete Instanz **nie**. Gibst du bei einer bestehenden Instanz `--name` oder `--sysop` an, die vom gespeicherten Wert abweichen, sagt `init` das ausdrücklich („wurde NICHT übernommen“). Name und Sysop änderst du dann in der Steuer-Oberfläche (Einstellungen) oder in `config/bbs.json`; ein vorhandenes Sysop-Konto wird dadurch nicht umbenannt.

## Zusatzpakete
SSH (`asyncssh`) und ZModem (`lrzsz`) sind optional. Auf dem Mac reicht ein Doppelklick auf `Zusatzpakete installieren.command`. Alles dazu steht auf der Seite „Zusatzpakete: SSH und ZModem“.

## Docker

```bash
docker build -t phosphor .
docker run -d -p 2323:2323 -v phosphor-data:/data -e PHOSPHOR_SYSOP_PASSWORD=geheim123 phosphor
```

## Konfiguration

`instance/config/bbs.json` – Name, Port, Sprachen, Limits, Sperrzeiten (siehe `phosphor/config.py`).
