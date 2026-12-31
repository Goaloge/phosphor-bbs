# Referenz: ftn.json

## Oberste Ebene

| Feld | Standard | Bedeutung |
|---|---|---|
| `enabled` | false | Netz einschalten (je Netz; fehlt es unter `networks`, gilt der obere Wert) |
| `address` | – | eigene Adresse, z. B. `2:240/9999` (Pflicht) |
| `origin` | leer | Text der Origin-Zeile |
| `domain` | leer | Domain des Netzes (ab 0.42.0), z. B. `fsxnet`: bei BinkP wird die Adresse als `21:1/100@fsxnet` gemeldet. Gilt je Netz und wird nicht vom Hauptnetz geerbt |
| `charset` | cp437 | Zeichensatz der Nachrichten |
| `binkp_port` | 0 | Port für ankommende Anrufe, 0 = keine |
| `binkp_host` | 0.0.0.0 | Lauschadresse dafür |
| `links` | [] | Gegenstellen, siehe unten |
| `areas` | {} | Echotag → `{"area": Kürzel, "name": Name, "group": Gruppe, "origin": Text}`; `origin` (ab 0.40.0) ersetzt die Origin-Zeile nur für dieses Echo (höchstens 56 Zeichen), `group` bündelt Echos für `@GRUPPE` bei AreaFix |
| `hub` | false | Hub-Betrieb |
| `max_hops` | 20 | Netmail mit mehr Via-Zeilen verwerfen (1–60) |
| `nodelist` | nodelist.* | Dateimuster der Nodelist |
| `nodelist_strict` | false | Netmail an unbekannte Knoten verbieten |
| `nodelist_accept_inbound` | false | gelieferte Nodelisten übernehmen (CRC geprüft) |
| `tic` | – | `enabled`, `areas` |
| `freq` | – | `enabled`, `areas`, `max_files` (10), `max_mb` (32), `daily` (50), `import_area` |
| `networks` | [] | weitere Netze mit eigenem `name`, `address`, `links`, `areas` |

## Je Gegenstelle (`links`)

| Feld | Standard | Bedeutung |
|---|---|---|
| `name` | Adresse | Anzeigename |
| `address` | – | Adresse der Gegenstelle (Pflicht) |
| `host` | leer | Rechnername zum Anrufen |
| `port` | 24554 | BinkP-Port |
| `password` | leer | Sitzungspasswort |
| `packet_password` | leer | Paketpasswort |
| `areas` | [] | Echos, die dieser Link bekommt |
| `poll_minutes` | 0 | Anruftakt, 0 = nicht automatisch |
| `netmail` | false | darf Netmail senden und empfangen |
| `bundle` | false | Pakete als ZIP-Bündel senden |
| `active` | true | `false`: ruht |
| `areafix_password` | leer | leer = AreaFix aus |
| `areafix_allow` | [] | Echo-Muster, die er bestellen darf |
| `uplink_password` | leer | unser AreaFix-Passwort dort |
| `route` | [] | Netmail an diese Muster über ihn |
| `default_route` | false | Netmail ohne bessere Route |
| `use_nodelist` | false | Adresse und Port aus der Nodelist |
| `tic_password` | leer | leer = kein TIC |
| `tic_areas` | [] | erlaubte TIC-Bereiche, `*` = alle |
| `filefix_password` | leer | leer = FileFix aus |
| `filefix_allow` | [] | Muster zum Selbstbestellen |
| `freq` | false | darf Dateien anfordern |
| `freq_password` | leer | Passwort dafür |

Beispiele stehen im Kapitel „Netzwerk“. Passwörter stehen im Klartext; schütze die Datei.
