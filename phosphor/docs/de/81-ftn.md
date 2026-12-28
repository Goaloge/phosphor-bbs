# FidoNet: Grundlagen

Standardmäßig ist das BBS ein **Endknoten (Leaf)**: Es tauscht Echomail und Netmail mit einem oder mehreren Uplinks aus und leitet nichts für andere Knoten weiter (Hub-Betrieb: siehe unten). Eingeschaltet wird es mit `config/ftn.json`:

```json
{
  "enabled": true,
  "address": "2:240/9999",
  "origin": "Meine Box",
  "binkp_port": 24554,
  "links": [
    {"name": "Hub", "address": "2:240/1", "host": "hub.example.org", "port": 24554,
     "password": "sitzungspasswort", "packet_password": "paketpw", "areas": ["FSX_GEN"],
     "poll_minutes": 60, "netmail": true}
  ],
  "areas": {"FSX_GEN": {"area": "fsx_gen", "name": "FSX General"}}
}
```

- `areas` verknüpft einen Echotag mit einem lokalen Nachrichtenbereich (wird beim Start angelegt). Ein Link bekommt nur die Echos aus seiner Liste `areas`.
- **Empfang (Tosser):** Pakete (Typ 2+) und ZIP-Bündel in `data/ftn/inbound`. Nur Pakete bekannter Links mit richtigem Paketpasswort werden angenommen; Dubletten (MSGID), Schleifen (eigener PATH-Eintrag) und unbekannte Echos werden aussortiert, Kaputtes landet in `data/ftn/bad`. Netmail an uns kommt in die private Post des Benutzers (unbekannter Empfänger: zum Sysop), Netmail für andere Knoten wird nicht weitergeleitet.
- **Senden (Scanner):** Neue Beiträge in verknüpften Bereichen und Netmail (Nachrichtenmenü `[T]`) werden zu Paketen in `data/ftn/outbound/<link>/`, mit MSGID, REPLY, CHRS, SEEN-BY, PATH, Tearline und Origin. Importierte Nachrichten werden nie zurückgeschickt.
- **BinkP:** Das BBS ruft Links mit `host` im Takt von `poll_minutes` an und nimmt mit `binkp_port` Anrufe entgegen (CRAM-MD5 oder Klartext-Passwort, Dateien in beide Richtungen, Bestätigung per M_GOT). Abgebrochene Empfänge werden fortgesetzt (siehe unten); keine Kompression, keine Verschlüsselung ohne TLS.
- Im Sysop-Menü zeigt `[W]` Links, Warteschlange und letzten Anruf; dort lassen sich Anrufen, Tossen und Scannen von Hand starten.
- **Wichtig:** Die Zusammenarbeit zweier eigener BBS-Instanzen ist getestet. Mit echten FidoNet-Mailern (binkd, Mystic, Synchronet) und einem echten Netz ist es **nicht getestet**. Für ein echtes Netz bitte zuerst mit dem Koordinator abstimmen (Knotennummer, Echo-Regeln) und mit einem Test-Echo anfangen. Das Passwort steht im Klartext in `ftn.json`; die Datei nur für den BBS-Benutzer lesbar machen.

## Netmail-Flags

Der Sysop (Stufe 200+) wird beim Schreiben einer Netmail nach der Versandart gefragt:

| Taste | Bedeutung |
|---|---|
| Enter | normal: geht beim nächsten Postaustausch |
| `C` | **Crash:** wird sofort gepackt und der zuständige Link gleich angerufen |
| `H` | **Hold:** wird nicht hingebracht, sondern wartet, bis die Gegenstelle uns anruft |
| `D` | **Direct:** nur an den Link, der selbst die Zieladresse ist, ohne Routing |

- Crash und Hold setzen auch das Flag in der Nachricht. Ohne Rechnernamen beim Link kann nicht angerufen werden.
- Gibt es für `D` keinen eigenen Link, sagt die BBS das und schickt die Netmail den normalen Weg. Es wird nie eine fremde Adresse einfach angewählt.
- Zurückgehaltene Pakete liegen in `data/ftn/outbound/<link>/hold/`.
- Andere Benutzer werden nicht gefragt, ihre Netmail ist immer normal.

## Echolisten importieren

Netze verteilen ihre Echos als `FIDONET.NA` (Nachrichten) und `FILEBONE.NA` (Dateien). So übernimmst du sie in `config/ftn.json`:

```
python3 -m phosphor import-echos FIDONET.NA --dir instance --link Uplink --dry-run
```

- `--dry-run` zeigt nur, was dazukäme. Lass es weg, um zu speichern; die alte Datei bleibt als `ftn.json.vor-import`.
- `--files` liest eine `FILEBONE.NA`, `--group NAME` setzt die Echo-Gruppe.
- `--link` ordnet die neuen Bereiche einem Link zu. Bestellt wird dadurch nichts: Schreibe AreaFix des Uplinks selbst.
- Vorhandene Echos bleiben unverändert. **Jeder neue Eintrag wird beim Neustart ein Brett.** Kürze die Liste vorher auf das, was du willst.

## Abgebrochene Übertragungen

BinkP setzt fort: Ein angefangener Empfang bleibt bis zu 7 Tage in `inbound/.partial/` und wird beim nächsten Mal ab dort angefordert (`M_GET`).

## Netmail im Postfach

Netmail an einen Benutzer deiner BBS landet in seinem privaten Postfach (Hauptmenü `[E]`). Sie ist mit **`@`** vor dem Absender gekennzeichnet, der Absender steht als „Name (Adresse)“. Mit **`[R]`** antwortest du darauf: Name und Adresse werden automatisch eingesetzt, der Betreff wird „Re: …“, und die Antwort geht beim nächsten Abruf als Netmail raus. Netmail an einen Namen, den es bei dir nicht gibt, bekommt der Sysop mit „[for Name]“ im Betreff.

## Echter Name statt Handle (ab 0.63.0)
Manche Netze erlauben nur echte Namen. Haken Sie beim Netz unter **Netze und Uplinks** „Nur mit echtem Namen schreiben“ an (in `ftn.json`: `"real_names": true`) und starten Sie die BBS neu. Dann stehen Beiträge in den Brettern dieses Netzes und Netmail dorthin unter dem **echten Namen** aus dem Profil. Fehlt er, fragt die BBS beim Schreiben danach (Vor- und Nachname) und speichert ihn. Über NNTP und QWK wird ein Beitrag ohne echten Namen abgewiesen. Eingehende Netmail an den echten Namen wird zugestellt. Überall sonst bleibt es beim Handle.

## PING, Zeitzone, Rücksendung (ab 0.64.0)
- **PING:** Netmail an den Namen „PING“ an deine Adresse wird automatisch mit „Pong“ und dem genommenen Weg beantwortet.
- **Zeitzone:** Ausgehende Echomail und Netmail tragen `TZUTC`.
- **Hinweis:** Vor dem Schreiben einer Netmail sagt die BBS, dass sie unterwegs gelesen werden kann.
- **Als Hub:** Weitergeleitete Netmail ohne Route (oder in einer Schleife) geht mit Begründung an den Absender zurück.
- **Zone Mail Hour** hält die BBS nicht von selbst ein.

## ANSI-Bilder in Netzbrettern

Viele Echos verschicken Bilder als ANSI-Grafik. Phosphor behält beim Einlesen nur die Farb- und Cursorbefehle und berechnet daraus beim Lesen das fertige Bild (80 Spalten). Andere Steuerbefehle erreichen das Terminal nicht. Ohne ANSI-Terminal, beim Zitieren sowie über NNTP und POP3 erscheint das Bild als Text ohne Farben. Nachrichten, die bis Version 1.0.11 eingelesen wurden, werden beim Anzeigen wiederhergestellt.
