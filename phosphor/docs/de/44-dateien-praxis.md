# Praxis: eine Dateisammlung aufbauen

## Struktur überlegen
```
Programme
  DOS
  Linux
Texte
Uploads      (hierhin laden Benutzer)
```

## Bereiche anlegen
1. Oberfläche → Bereiche, Reiter Dateien.
2. Je Bereich Sicht-, Download- und Uploadstufe setzen. In Sammlungen, in die niemand hochladen soll, Uploadstufe 200.
3. Willst du Bestand auf einer zweiten Platte, trage sie zuerst unter „Weitere erlaubte Ordner“ (`file_roots`) ein und starte neu.

## Vorhandene Dateien einstellen
1. Dateien in den Ordner des Bereichs kopieren.
2. Beschreibungen als `FILES.BBS` dazulegen:

```
PROG1.ZIP  Ein kleiner Editor
SPIEL.ZIP  Sokoban für DOS
```

3. Probelauf:

```bash
python3 -m phosphor mass-upload --dir instance --dry-run
```

4. Passt die Liste, ohne `--dry-run` wiederholen.

## Uploads betreuen
- `upload_approval` anlassen.
- Virenscanner eintragen (`scan_command`), wenn Fremde hochladen.
- Freigeben mit Sysop-Menü `S` → `P`; dabei Beschreibung prüfen.

## Regelmäßig prüfen
`python3 -m phosphor files-check --dir instance` findet Dateien, die auf der Platte fehlen.
