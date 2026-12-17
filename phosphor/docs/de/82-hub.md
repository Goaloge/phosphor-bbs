# FidoNet: Hub-Betrieb

Mit `"hub": true` in `ftn.json` wird aus dem Endknoten ein Hub für eigene Downlinks:

```json
{
  "hub": true, "max_hops": 20,
  "links": [
    {"name": "Uplink", "address": "2:240/1", "host": "hub.example.org", "password": "...", "areas": ["FSX_GEN"],
     "netmail": true, "default_route": true},
    {"name": "Downlink", "address": "2:240/10", "password": "...", "packet_password": "...", "areas": ["FSX_GEN"],
     "netmail": true, "route": ["2:250/*"], "areafix_password": "geheim", "areafix_allow": ["FSX_*"]}
  ]
}
```

- **Echomail:** Was von einem Link kommt, wird lokal gespeichert und an alle anderen Abonnenten des Echos weitergegeben. Ein Link bekommt eine Nachricht nicht, wenn er schon in SEEN-BY oder PATH steht oder sie von ihm stammt. SEEN-BY (alle Abonnenten) und PATH (wir) werden ergänzt; Schleifen und Dubletten werden verworfen. Der Echo muss in `areas` stehen (wird lokal gespeichert), und der Absender muss ihn abonniert haben.
- **Netmail-Routing:** Netmail für andere Knoten geht an den Link mit genau dieser Adresse, sonst an den mit dem längsten passenden `route`-Muster (`*` und `?` erlaubt), sonst an den Link mit `default_route`. Nur Links mit `"netmail": true` dürfen Netmail einliefern oder bekommen. Sie geht nie zurück an den Absender, und mehr als `max_hops` Via-Zeilen werden verworfen. Netmail der eigenen Benutzer folgt denselben Routen.
- **AreaFix:** Netmail an `AreaFix` (oder `AreaMgr`) an unsere Adresse, Betreff = `areafix_password` des Links. Zeilen im Text: `+ECHO` oder `ECHO` abonniert, `-ECHO` bestellt ab, `%LIST` zeigt verfügbare Echos, `%QUERY` die eigenen Abos, `%HELP` die Hilfe. `%ALL` abonniert alle erlaubten Echos, `%-ALL` bestellt alle ab. `%RESCAN ECHO 100` schickt die letzten 100 Nachrichten eines abonnierten Echos erneut (ohne Zahl 50, höchstens 500 je Anfrage). Abonnieren geht nur für Echos aus `areas`, die zu einem Muster in `areafix_allow` passen (leer = nichts). Ohne `areafix_password` ist AreaFix für den Link aus. Die Antwort kommt als Netmail. Die Abos stehen in `data/ftn/subscriptions.json` und überschreiben die Liste aus `ftn.json`.
- **Nicht dabei:** Zonengate-Logik und die Weiterleitung nicht lokal gespeicherter Echos. Das Datum weitergeleiteter Nachrichten wird nicht erhalten, sondern neu gesetzt; Netmail-Flags fremder Nachrichten werden beim Weiterleiten nicht übernommen. Die Nodelist hat eine eigene Seite, Netmail-Flags stehen auf der Seite „FidoNet“.
- Auch der Hub-Betrieb ist nur zwischen eigenen BBS-Instanzen getestet (Leaf → Hub → Leaf über echtes BinkP), nicht mit echten Fido-Mailern.

## Echo-Gruppen

Statt jedes Echo einzeln freizugeben, fasst du Bretter zu Gruppen zusammen. Die Gruppe steht beim Echo, die Freigabe beim Link:

```json
"areas": {"FSX_GEN": {"area": "fsx_gen", "name": "General", "group": "ALLGEMEIN"}},
"links": [{"name": "Point", "address": "2:240/2", "areafix_password": "geheim", "areafix_allow": ["@ALLGEMEIN", "FSX_BOT"]}]
```

- `@NAME` in `areafix_allow` erlaubt alle Echos der Gruppe, auch später hinzugefügte. Muster wie `FSX_*` gelten daneben weiter.
- Die Gegenstelle schreibt an AreaFix `+@NAME`, um alle erlaubten Echos der Gruppe zu bestellen, und `-@NAME`, um sie abzubestellen. Echos, die später in die Gruppe kommen, werden **nicht** von selbst abonniert.
- `%LIST` zeigt die Gruppe hinter jedem Echo, die Antwort auf `+@NAME` nennt jedes geänderte Echo.
- Groß und klein ist egal. In der Oberfläche steht das Feld „Gruppe“ beim Brett unter Echomail.
