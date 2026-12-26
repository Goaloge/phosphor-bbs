# FidoNet: Dateien per TIC und FREQ

Dateien im FidoNet: Zu jeder per BinkP gelieferten Datei gehört eine `.TIC`-Steuerdatei. FREQ ist die Anforderung einer Datei bei einem Link. Beides gehört in `config/ftn.json`:

```json
"tic":  {"enabled": true, "areas": {"NODELIST": {"area": "nodelist", "name": "Nodelisten"}}},
"freq": {"enabled": true, "areas": ["utils"], "max_files": 10, "max_mb": 32, "daily": 50, "import_area": ""}
```
und pro Link `"tic_password": "..."`, `"tic_areas": ["NODELIST"]` (`"*"` = alle), `"freq": true`, optional `"freq_password": "..."`.
- **TIC-Empfang:** Die `.TIC` muss von einem bekannten Link kommen und dessen `tic_password` tragen. Der Bereich muss unter `tic.areas` stehen und dem Link erlaubt sein. Größe (`Size`) und CRC32 (`Crc`, Pflicht) werden gegen die Datei geprüft. Die Datei landet im zugeordneten BBS-Dateibereich (wird bei Bedarf angelegt; nur der Sysop darf dort hochladen). Dubletten (gleicher Inhalt) und Schleifen (unsere Adresse im `Path`) werden verworfen. `Replaces` löscht ältere Versionen im selben Bereich (nur Namensmuster, höchstens 20 Dateien). Alles Unbrauchbare landet mit seiner Datei in `data/ftn/bad`. Eine TIC, deren Datei noch fehlt, wartet bis zu 3 Tage.
- **Hub:** Mit `"hub": true` wird die Datei an alle Links weitergegeben, die den Bereich abonniert haben, nicht an den Absender und nicht an Links in `Seenby`/`Path`. `Path` und `Seenby` werden ergänzt, `Pw` und `To` pro Link neu gesetzt.
- **FREQ-Auskunft:** Ein Link mit `"freq": true` schickt eine `.REQ`-Datei, das BBS antwortet in derselben BinkP-Sitzung. Es gibt Dateien aus `data/ftn/freq/` und aus den unter `freq.areas` genannten BBS-Dateibereichen heraus, Platzhalter `*` und `?` sind erlaubt, dazu der Sondername `NODELIST`. Es gelten `max_files` pro Anfrage, `max_mb` insgesamt und `daily` Dateien pro Link und Tag. Ist `freq_password` gesetzt, muss die Anfrage `!passwort` enthalten.
- **FREQ-Anforderung:** Sysop-Menü `[W]` → `[R]`: Link wählen, Dateinamen und Passwort eingeben. Die Anforderung geht beim nächsten Anruf mit; die Antwort kommt in derselben Verbindung. Sie landet in `data/ftn/freq_in/`, oder im Dateibereich `import_area`, falls gesetzt (Dubletten werden ausgesiebt). Offene Anforderungen verfallen nach 7 Tagen.
- **Nicht dabei:** Magic-Namen außer `NODELIST`, FREQ-Antworten bei ausgehenden Anrufen (nur beim Annehmen eines Anrufs). Der Code ist nur gegen selbst erzeugte TICs und gegen zwei Phosphor-Instanzen getestet, nicht gegen binkd, Mystic oder Synchronet.

## Dateibereiche beim Hub bestellen (ab 0.58.0)

Dateibereiche entstehen erst, wenn die erste Datei eines Bereichs per TIC eintrifft, und dafür musst du den Bereich beim Hub bestellen. In der Oberfläche unter **Netzwerk → Dateien (TIC)** (ab 0.94.1; vorher auf der Seite der Bretter), bei dem Uplink unter „FileFix bei …“:

1. **Liste anfordern.** Die Antwort kommt nach dem nächsten Abruf als Netmail beim Sysop.
2. **Liste neu laden**: Die Bereiche des Hubs erscheinen zum Ankreuzen (ab 0.94.1, ebenso bei den Brettern). Ankreuzen und **Angekreuzte bestellen** drücken. Was in der Liste fehlt, schreibst du in das Feld **Von Hand** (durch Leerzeichen getrennt) und drückst **Bestellen**. Mit **Abbestellen** gibst du einen Bereich wieder ab.
3. Nach dem nächsten Abruf schickt der Hub die Dateien. Mit „Dateibereiche automatisch anlegen“ legt die BBS jeden neuen Bereich selbst an, im Ordner des Netzes und alphabetisch einsortiert.

Voraussetzung: „Netmail über diesen Link“ ist an und der Uplink hat sein AreaFix-Passwort, das auch für FileFix gilt.

## Auto-Hatch: eigene Dateien verteilen

Mit `"hatch": true` beim TIC-Bereich (oder dem Haken in der Oberfläche unter Dateien & FREQ) geht jede **neue** Datei dieses Bereichs von selbst ins Netz:

```json
"tic": {"enabled": true, "areas": {"UTIL": {"area": "util", "name": "Werkzeuge", "hatch": true}}}
```

- Empfänger sind alle Links mit `tic_password`, deren `tic_areas` den Bereich enthalten (oder `"*"`).
- Was beim Einschalten schon im Bereich liegt, wird **nicht** verschickt. Wer den Haken entfernt und wieder setzt, beginnt neu.
- Verschickt werden nur freigegebene Dateien, keine wartenden Uploads. Per TIC empfangene Dateien gelten als bekannt.
- Geprüft wird etwa alle 30 Sekunden und vor jedem Anruf. Beschreibung der Datei wird zu `Desc`/`LDesc`.
- Namen mit Leerzeichen oder Sonderzeichen gehen über TIC nicht; sie stehen als Warnung im Protokoll.
- Der Stand steht in `data/ftn/hatched.json`.
- Vorsicht: Lädt jemand in den Bereich hoch und du gibst die Datei frei, geht sie ins Netz. Setze das Upload-Recht entsprechend.
