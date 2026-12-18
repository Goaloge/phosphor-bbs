"""Balance-Simulation: KI-Hacker spielen viele Tage, damit man Zahlen vor dem Echtbetrieb prüfen kann.

    python simulate.py [Spieler] [Tage]
"""
import os
import random
import statistics
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import balance      # noqa: E402
import engine       # noqa: E402
import scene        # noqa: E402
import season       # noqa: E402
import world        # noqa: E402


class Clock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def __call__(self):
        return self.now


def play_scene(sc, rng, limit=400.0):
    """Einfache KI: Sicherungen nacheinander öffnen, Aktion, Logs löschen, trennen."""
    t = 0.0
    while not sc.finished and t < limit:
        t += 0.5
        sc.tick(t)
        sc.events = []
        if sc.finished:
            break
        if rng.random() < 0.85:                               # Reaktionszeit eines Menschen
            continue
        if sc.acted:
            if sc.logs == 0:
                sc.disconnect()
            elif "logs" not in sc.running:
                sc.start_tool("logs", t)
            continue
        for k in list(sc.sec):
            if sc.state[k] == "locked":
                why = sc.start_tool(k, t)
                if why in ("weak", "notool"):
                    sc.disconnect()                           # kann das Ziel nicht knacken
                    return sc.result()
        if sc.can_act() and rng.random() < 0.8:
            sc.act(t)
    sc.disconnect()
    return sc.result()


def can_do(p, skey):
    sec = balance.security_for(world.SERVERS[skey]["diff"])
    return all(p["tools"].get(k, 0) >= v for k, v in sec.items()) and p["comps"]["ram"]["lv"] >= 1


def shop(game, pid):
    while True:
        p = game.player(pid)
        options = []
        for k in ("pass", "fire", "mon", "enc"):
            if p["tools"].get(k, 0) < 6:
                options.append((game.price(balance.tool_cost(p["tools"].get(k, 0) + 1), k), "tool", k))
        for k in ("net", "cpu", "ram", "disk", "case", "shield"):
            lv = p["comps"][k]["lv"]
            if lv < balance.MAX_LEVEL:
                options.append((game.price(balance.component_cost(lv + 1), k), "comp", k))
        options = [o for o in options if o[0] <= p["credits"] - 20]
        if not options:
            return
        cost, kind, key = min(options)
        try:
            game.buy_tool(pid, key) if kind == "tool" else game.buy_component(pid, key)
        except engine.GameError:
            return


def simulate(players=20, days=30, seed=1):
    rng = random.Random(seed)
    clock = Clock()
    tmp = tempfile.mkdtemp()
    game = season.Season(os.path.join(tmp, "sim.db"), rng=rng, clock=clock)
    game.db.execute("PRAGMA synchronous=OFF")
    ids = ["ki%02d" % i for i in range(players)]
    stats = {"hacks": 0, "busted": 0, "done": 0}
    for _ in range(days):
        clock.now += 86400
        for pid in ids:
            p = game.login(pid, pid)
            for c in p["board"]:
                if len(game.player(pid)["active"]) >= 3:
                    break
                if can_do(game.player(pid), c["server"]):
                    try:
                        game.accept(pid, c["id"])
                    except engine.GameError:
                        pass
            for _ in range(12):
                p = game.player(pid)
                if p["actions"] < balance.SCENE_COST:
                    break
                targets = [c["server"] for c in p["active"] if can_do(p, c["server"])]
                if not targets:
                    break
                skey = targets[0]
                try:
                    hops = min(2, world.max_hops(p["comps"]["net"]["lv"]))
                    pp, s, contract, extras = game.begin_hack(pid, skey, list(range(hops)))
                except engine.GameError:
                    break
                sc = scene.Scene(s, contract["kind"] if contract else "steal", pp["tools"], pp["comps"], hops,
                                 pp["suspicion"], False, 0.0, extras["factor"], extras["login"])
                result = play_scene(sc, rng)
                out = game.end_hack(pid, skey, result, hops)
                stats["hacks"] += 1
                stats["busted"] += bool(out["busted"])
                stats["done"] += bool(out["contract"])
            for item in list(game.player(pid)["data"]):
                game.sell_data(pid, item["id"])
            shop(game, pid)
    final = [game.player(pid) for pid in ids]
    stats.update(
        median_credits=statistics.median(p["credits"] for p in final),
        max_rep=max(p["rep"] for p in final), median_rep=statistics.median(p["rep"] for p in final),
        busted_share=stats["busted"] / max(1, stats["hacks"]),
        broke=sum(1 for p in final if p["credits"] < 20),
        top_net=max(p["comps"]["net"]["lv"] for p in final))
    game.close()
    return stats


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    d = int(sys.argv[2]) if len(sys.argv) > 2 else 30
    for k, v in simulate(n, d).items():
        print("%-15s %s" % (k, v))
