# DOS-Doors: Technik

System → Doors → Art „DOS-Door“: Spielordner (wird Laufwerk C:), Startbefehl und bei Bedarf der Pfad zu DOSBox-X. DOSBox-X und die Spiele installierst du selbst. Die BBS stellt COM1 als virtuelles Modem bereit und schreibt `DOOR.SYS`, `DOOR32.SYS` und `DORINFO1.DEF` nach `C:\\NODE<n>` (Platzhalter `{drop}`, Leitung `{node}`).

- **Automatisch installieren:** System → Doors → „DOS-Spiel installieren“ nimmt ein ZIP oder einen Ordner, legt die Dateien unter `<instanz>/doors/` ab, rät Startprogramm und Einrichtungsprogramm und legt die Door an. „DOSBox zum Einrichten öffnen“ zeigt das Fenster auf diesem Rechner. Heruntergeladen wird nichts. Der Ordner `doors/` ist in der Sicherung.
- Viele Spiele brauchen einen FOSSIL-Treiber (BNU oder X00): in den Spielordner legen und vor dem Spiel im Startbefehl laden.
- Zum Einrichten „DOSBox-Fenster zeigen“ einschalten. „Nur ein Anrufer zur Zeit“ lässt man an, wenn das Spiel nicht mehrfach laufen kann.
- Geprüft mit DOSBox-X auf dem Mac (Text in beide Richtungen), noch nicht mit einem echten Door-Spiel und nicht unter Windows oder Linux.
- **Übrig gebliebene Prozesse:** Beim Start beendet die BBS DOSBox-Prozesse, die von ihren DOS-Doors noch laufen (macOS/Linux). DOSBox, das du selbst geöffnet hast, bleibt unberührt.
