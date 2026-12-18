"""Die feste Karte des Netzes: Regionen, Server, Relais."""

# (Region-Schlüssel, Mindest-Netzwerkstufe, Server: (Schlüssel, Schwierigkeit))
REGIONS = (
    ("hafen", 1, (("kiosk", 1), ("fisch", 1), ("baecker", 2), ("bibo", 2))),
    ("industrie", 2, (("stahl", 2), ("lager", 3), ("spedi", 3), ("werke", 3))),
    ("bank", 3, (("spark", 3), ("notar", 4), ("versich", 4), ("kredit", 4))),
    ("regierung", 4, (("melde", 5), ("steuer", 5), ("halb", 5), ("archiv", 6))),
    ("campus", 2, (("mensa", 2), ("rechen", 3), ("labor", 3), ("forsch", 4))),
    ("markt", 3, (("pfand", 3), ("hehl", 4), ("tausch", 4), ("dunkel", 5))),
)
RELAYS = ("kirche", "schule", "hallenbad", "bahnhof", "kino", "friedhof", "turnhalle", "gaertnerei")


def servers():
    out = {}
    for ridx, (rkey, need, items) in enumerate(REGIONS):
        for skey, diff in items:
            out[skey] = {"key": skey, "region": rkey, "ridx": ridx, "need": need, "diff": diff}
    return out


SERVERS = servers()


def reachable(net_level):
    return [s for s in SERVERS.values() if s["need"] <= net_level]


def max_hops(net_level):
    return min(9, net_level + 1)


def event_for(day):
    """Das Ereignis des Tages (für alle gleich): {'kind': ..., 'region': Schlüssel oder None}."""
    import random
    rng = random.Random("event|" + day)
    kind = rng.choice(("none", "none", "blackout", "audit", "sale", "rumors"))
    region = rng.choice(REGIONS)[0] if kind in ("blackout", "audit") else None
    return {"kind": kind, "region": region}


def trace_factor(day, server):
    """Stromausfall: Rückverfolgung langsamer (x1,5); Prüfung: schneller (x0,7)."""
    ev = event_for(day)
    if ev["region"] == server["region"]:
        return 1.5 if ev["kind"] == "blackout" else 0.7
    return 1.0


# Kampagnen: je Konzern eine Kette von Aufträgen (Server, Art). Der letzte Schritt bringt mehr Gutachten-Seiten.
CAMPAIGNS = {
    "lindwurm": (("spark", "steal"), ("notar", "delete"), ("versich", "transfer"), ("kredit", "transfer")),
    "halbwert": (("werke", "steal"), ("lager", "delete"), ("halb", "steal"), ("archiv", "steal")),
    "amt": (("melde", "steal"), ("steuer", "delete"), ("forsch", "steal"), ("archiv", "steal")),
}


def campaign_pages(step, total):
    return 5 if step == total - 1 else 1
