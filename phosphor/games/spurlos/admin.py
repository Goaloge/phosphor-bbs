"""Sysop-Werkzeug (nur über die Kommandozeile, nicht im Spiel).

    python spurlos.py --admin status
    python spurlos.py --admin end [saved|shutdown]   Winter sofort beenden
    python spurlos.py --admin restart                 Tauwetter überspringen, neuer Winter
    python spurlos.py --admin days 60                 Länge des laufenden Winters setzen
    python spurlos.py --admin export NAME             alle Daten eines Hackers als JSON
    python spurlos.py --admin delete NAME             Hacker samt Post, Funk, Angeboten löschen
"""
import json


def run(game, argv):
    cmd = argv[0] if argv else "status"
    arg = argv[1] if len(argv) > 1 else ""
    if cmd == "status":
        s = game.season_info()
        n = game.db.execute("SELECT COUNT(*) FROM player").fetchone()[0]
        return "Winter %d: %s, Tag %d/%d, Gutachten %d/%d, %d Hacker" % (
            s["no"], s["state"], s["day"], s["days"], s["pages"], s["goal"], n)
    if cmd == "end":
        game.force_end(arg or "shutdown")
        return "Winter beendet."
    if cmd == "restart":
        game.force_restart()
        return "Neuer Winter."
    if cmd == "days" and arg.isdigit():
        game.set_days(int(arg))
        return "Länge gesetzt."
    if cmd in ("export", "delete") and arg:
        row = game._find(arg)
        if row is None:
            return "Unbekannter Hacker: %s" % arg
        if cmd == "export":
            return json.dumps(game.export_player(row["id"]), indent=2, ensure_ascii=False)
        game.delete_player(row["id"])
        return "%s gelöscht." % row["name"]
    return "Unbekannter Befehl. Siehe: python spurlos.py --help"
