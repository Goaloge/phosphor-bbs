# Funkstille – Door Game für Phosphor BBS

Die Welt ist verstummt. Als Funker suchst du Frequenzen ab, fährst mit dem Rover über die Karte,
entschlüsselst Sprüche, übertönst Störgeister, baust ein Relaisnetz und findest Heddas Logbuch – bis das Netz
NULLPUNKT erreicht. Allein spielbar oder mit allen Anrufern der BBS.
Deutsch und Englisch, ANSI 80×24, nur Python-Standardbibliothek (ab 3.9). *English summary at the bottom.*

## Spielen

| Allein | Gemeinsam |
|---|---|
| Karte mit 16×8 Feldern erkunden, Ruinen und Städte plündern | ein Relaisnetz für alle: Jeder kann an fremde Masten anbauen |
| fünf Sorten Funksprüche, Störgeister | Störsender gemeinsam zerstören, Beute nach Anteil |
| Werkstatt, Ränge, täglicher Auftrag | Schrott-Pakete mit Gruß, Postfach |
| Heddas Logbuch (12 Seiten) und Finale | Code-Duelle, sofort live oder zeitversetzt; Rangliste und „Äther“ |

- 20 Strom pro Kalendertag; ein Durchgang dauert allein mehrere Wochen, gemeinsam geht es schneller
- Wer gerade spielt, ist im Hauptmenü und auf der Karte zu sehen; Äther, Karte und Duelle aktualisieren sich selbst
- Mehrere Nodes gleichzeitig: jede Aktion ist eine SQLite-Transaktion
- Karte: `W A S D` oder Pfeiltasten fahren, `B` Relais bauen, `X` auf den Störsender feuern, `C` zum Bunker

## Installieren

Den Ordner `phosphor/games/funkstille` auf den Rechner der BBS kopieren (liegt er im Phosphor-Verzeichnis, ist nichts
zu tun) und das Installationsskript mit dem **Instanzordner** aufrufen – dem mit `config/bbs.json`.

**macOS**

```bash
python3 phosphor/games/funkstille/install.py instance
```

**Linux und Raspberry Pi** – als der Benutzer, unter dem die BBS läuft, damit sie den Spielstand schreiben kann:

```bash
sudo -u BBSBENUTZER python3 phosphor/games/funkstille/install.py /pfad/zur/instanz
```

(Läuft die BBS unter deinem eigenen Konto, ohne `sudo -u ...`.)

**Windows** (Eingabeaufforderung oder PowerShell)

```bat
py phosphor\games\funkstille\install.py instance
```

**Docker:** Ordner in den Container kopieren und dort gegen `/data` installieren:

```bash
docker cp phosphor/games/funkstille CONTAINER:/data/funkstille-setup
```

```bash
docker exec CONTAINER python3 /data/funkstille-setup/install.py /data
```

Danach erscheint im Spielemenü (`[G]`) **[F] Funkstille / Radio Silence**. Ein Neustart ist nicht nötig.

## Was das Skript tut

- kopiert das Spiel nach `<instanz>/doors/funkstille/`
- sichert `config/doors.json` als `doors.json.vor-funkstille-<Zeit>` und ergänzt einen Eintrag;
  vorhandene Doors bleiben unverändert
- ist die Taste belegt, bricht es ab: `--key X` wählt eine andere; `--level 20` setzt die Mindeststufe

**Aktualisieren:** neue Version holen und `install.py` erneut aufrufen. Spielstand und eigene Änderungen am
Eintrag bleiben. **Entfernen:** `install.py <instanz> --uninstall` (Spielstand bleibt liegen).

**Umzug:** Der Eintrag enthält den vollen Pfad zum Spiel. Nach dem Verschieben der Instanz `install.py`
einmal erneut aufrufen. Der Spielstand liegt in `doors/funkstille/data/funkstille.db` und wird mit `doors/`
gesichert.

## Tests

```bash
python3 -m unittest discover -s phosphor/games/funkstille/tests
```

## English

*Radio Silence* is a door game for Phosphor BBS: explore a shared map, decode messages, fight static ghosts and
rebuild the relay net alone or together, destroy jammers, send parcels and duel other callers. The language follows the caller's BBS setting. Install with
`python3 phosphor/games/funkstille/install.py <instance>` (Windows: `py`), remove with `--uninstall`.
Your `doors.json` is backed up first; save games survive updates.
