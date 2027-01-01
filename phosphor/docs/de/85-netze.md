# FidoNet: mehrere Netze

Die Angaben oben in `ftn.json` sind das Hauptnetz. Weitere Netze stehen unter `networks`, jedes mit eigenem Namen, eigener Adresse, eigenen Links und Echos:

```json
{
  "enabled": true, "address": "2:240/9999", "binkp_port": 24554,
  "links": [ ... ], "areas": { ... },
  "networks": [
    { "name": "fsxnet", "address": "21:1/100",
      "links": [ { "name": "fsx-Uplink", "address": "21:1/1", "host": "...", "password": "...", "packet_password": "...", "areas": ["FSX_GEN"], "netmail": true } ],
      "areas": { "FSX_GEN": { "area": "fsx_gen", "name": "fsxNet General" } } }
  ]
}
```

- Jedes Netz braucht eine **eigene Zone**, und ein Echo- oder TIC-Name darf nur in einem Netz stehen. Sonst startet die BBS mit einer Fehlermeldung nicht, und die Oberfläche speichert die Datei nicht.
- **Domain (ab 0.42.0):** Manche Uplinks erwarten die Adresse mit Domain, zum Beispiel `21:1/100@fsxnet`. Trage sie je Netz ein (Oberfläche: Netzwerk → Netze und Uplinks, Feld „Domain“, oder `"domain"` in `ftn.json`). Erlaubt sind Kleinbuchstaben, Ziffern, `_`, `.` und `-`. Leer heißt: ohne Domain melden, wie bisher. Die Domain wird nicht vom Hauptnetz geerbt. Adressen, die die Gegenstelle mit Domain schickt, wurden schon vorher angenommen.
- `origin`, `charset`, `max_hops` und `hub` gelten vom Hauptnetz, solange das Netz nichts Eigenes angibt. `tic`, `freq` und `nodelist` stellt jedes Netz für sich ein.
- **Name (ab 1.0.38):** In der Oberfläche hat jede Netzkarte das Feld „Name des Netzes“ (`title`), auch die erste. Die Karte und der Ordner im Nachrichten- und Dateibaum heißen so.
- Ein BinkP-Port bedient alle Netze (`binkp_port` steht oben in `ftn.json`; in der Oberfläche unter „Für alle Netze“).
- **Ein- und ausschalten (ab 1.0.38):** Jedes Netz hat seinen eigenen Schalter („Netz eingeschaltet“, `"enabled"` je Netz). Ein abgeschaltetes Netz ruft nicht an, nimmt nichts an und sendet nichts; Beiträge und Netmail warten, bis es wieder an ist. Fehlt der Eintrag bei einem weiteren Netz, gilt der Wert von oben. Nach dem Ändern die BBS neu starten.
- Ordner eines weiteren Netzes: `data/ftn/nets/<name>/` (Eingang, Ausgang, Nodelist, Abos).
- **Reihenfolge (ab 0.57.1):** Die Bretter und Dateibereiche im Ordner des Netzes stehen alphabetisch. Neue ordnen sich selbst ein, solange du die Reihenfolge nicht von Hand geändert hast.
- **Anzeigename (ab 0.57.0):** `title` im Netz-Eintrag, zum Beispiel `"title": "RetroNet"`. So heißt der Ordner im Nachrichten- und Dateibaum, mit Groß- und Kleinschreibung (höchstens 40 Zeichen). Leer = der Kurzname. Trägst du ihn später nach oder änderst ihn, wird der vorhandene Ordner mit allen Brettern umbenannt. Oberfläche: Netzwerk → Netz → Anzeigename.
- Netmail geht anhand der Zone der Zieladresse ins passende Netz.

## Verschlüsselt: BinkP über TLS

Ohne TLS gehen Post und Dateien lesbar über die Leitung. Sind beide Seiten dafür eingerichtet, läuft BinkP verschlüsselt.

**Angerufen werden:** Zertifikat erzeugen (`python3 -m phosphor cert`), dann in `ftn.json` `"binkp_tls_port": 24553` setzen (oder in der Oberfläche „BinkP-TLS-Port“) und die BBS neu starten. Der normale `binkp_port` bleibt daneben bestehen. Beim Start steht der Fingerabdruck im Protokoll; gib ihn deiner Gegenstelle auf einem anderen Weg.

**Anrufen:** beim Link `"tls": true`, als `port` den TLS-Port der Gegenstelle und bei einem selbst erzeugten Zertifikat `"tls_fingerprint": "…"` eintragen. Ohne Fingerabdruck wird nur ein Zertifikat einer anerkannten Zertifizierungsstelle akzeptiert. Stimmt die Prüfung nicht, wird nichts gesendet, auch nicht das Passwort.

**Hinweise:** Es ist TLS von Anfang an auf einem eigenen Port, kein Umschalten mitten in der Sitzung. Einen allgemein festgelegten Port gibt es nicht, sprich ihn ab. Getestet ist Phosphor mit Phosphor, andere Mailer nicht. Nach `python3 -m phosphor cert` mit neuem Zertifikat ändert sich der Fingerabdruck.


## Netz-Adressen im Nachrichtenmenü (ab 1.0.39)

Das Nachrichtenmenü zeigt je eingeschaltetem Netz eine Zeile mit deinem Namen und der Adresse der BBS, zum Beispiel `fsxNet  Name@21:4/120`. In Netzen mit Echtnamenpflicht steht dein echter Name, lange Einträge bekommen eine eigene Zeile. Die Netznamen kommen von den Netzkarten in der Oberfläche. Bei einem Menü mit ANSI-Bild liegt der Kasten unten im Bild; passt er nicht zwischen die Punkte und die Eingabezeile, fehlt er. `"netbox": false` beim Menü `messages` in `menus.json` schaltet ihn ab.

**Gestalten und abschalten (ab 1.0.40):** Der Kasten ist das Bild `netbox` des Themes und wird im ANSI-Editor unter „Nachrichten und Post“ geändert (je Sprache `netbox.de` und `netbox.en`). Die Zeile mit `|XN` (Netzname) und `|XA` (Name@Adresse) wiederholt die BBS für deine Netze; zwei `|XN` in der Zeile ergeben zwei Spalten. Ein Feld ist so breit wie der Platzhalter samt den Leerzeichen dahinter. Echte Namen werden nie abgekürzt: Passt ein Eintrag nicht in die Spalte, bekommt er eine eigene Zeile. Ganz abschalten: Einstellungen → „Netz-Adressen im Nachrichtenmenü“ (`netbox_show`). Jeder Anrufer kann den Kasten für sich unter „Profil bearbeiten“ ausblenden.

**Ein Hub, mehrere Netze:** Liefert ein Hub TIC-Dateien mehrerer Netze in einer Sitzung, sortiert die BBS sie nach der Absenderadresse in das passende Netz ein. Jedes Netz braucht dafür seine Gegenstelle mit TIC-Passwort.

**Nodelisten kleiner Netze:** Kommt per TIC eine Datei wie `CNET.z01` oder `FSXNET.Z01`, prüft die BBS den Inhalt (Kopfzeile, Prüfsumme, eigene Zone) und übernimmt sie in den Nodelist-Browser. Voraussetzung ist der Haken „Neue Nodelisten automatisch übernehmen“ beim Netz.
