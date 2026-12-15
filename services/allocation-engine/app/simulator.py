"""Simulateur d'épargne : projette les comptes réels (et des comptes fictifs) mois par mois selon des réglages choisis à l'écran.
Fonctions pures. Les taux sont ceux de la base ou ceux que la personne saisit ; ce ne sont pas des prévisions."""

INVESTED = ("pea", "cto", "assurance_vie", "per")
LIQUID = ("courant", "livret")
EXTRA = 100     # € de plus par mois, pour comparer les comptes entre eux
# Comptes que l'on peut ajouter pour voir (aucun taux ici : ils viennent de regulated_rates et des réglages)
OPENABLE = [("livret_a", "Livret A", "livret"), ("ldds", "LDDS", "livret"), ("lep", "LEP (sous conditions de revenus)", "livret"),
            ("autre", "Livret bancaire", "livret"), ("pea", "PEA", "pea"), ("assurance_vie", "Assurance-vie", "assurance_vie"),
            ("cto", "Compte-titres", "cto"), ("per", "PER", "per"), ("libre", "Autre placement", "autre")]


def market_share(type_: str, reading: dict | None) -> float:
    """Part (%) qui bouge avec la Bourse : lignes du relevé de la banque, hors espèces et fonds en euros ; sans relevé, tout le placement."""
    if type_ not in INVESTED:
        return 0
    cash = float((reading or {}).get("cash") or 0)
    lines = sum(float(p.get("value") or 0) for p in (reading or {}).get("lines") or [])
    return round(100 * lines / (lines + cash)) if lines + cash > 0 else 100


def default_rate(type_: str, kind: str | None, own: float | None, rates: dict[str, float], gross: float, share: float) -> tuple[float, str]:
    """Taux annuel de départ et son origine : compte, officiel, hypothese, a_saisir."""
    if own is not None:
        return float(own), "compte"
    if type_ == "livret":
        rate = rates.get("livret_a" if kind == "livret_jeune" else kind or "")
        return (rate, "officiel") if rate is not None else (0.0, "a_saisir")
    if type_ in INVESTED:       # la part hors Bourse est comptée au taux du Livret A
        return round(gross * share / 100 + rates.get("livret_a", 0) * (1 - share / 100), 2), "hypothese"
    return (0.0, "compte") if type_ == "courant" else (0.0, "a_saisir")


def grow(balance: float, monthly: float, rate: float, months: int, ceiling: float | None = None, share: float = 0,
         crash_pct: float = 0, crash_month: int = 0) -> tuple[list[float], list[float], int | None]:
    """Valeur mois par mois, versements refusés cumulés (plafond atteint) et mois où le plafond bloque pour la première fois.
    Versement en début de mois. Le plafond limite les versements, pas les intérêts."""
    g = (1 + rate / 100) ** (1 / 12)
    v, over, full = balance, 0.0, None
    values, overs = [v], [0.0]
    for m in range(1, months + 1):
        put = monthly
        if monthly > 0 and ceiling is not None:
            put = min(monthly, max(0.0, ceiling - v))
            if put < monthly and full is None:
                full = m
        over += monthly - put
        v = v + put
        v = v * g if v > 0 else v           # un découvert ne « rapporte » pas
        if m == crash_month and v > 0:
            v *= 1 - crash_pct / 100 * share / 100
        values.append(v)
        overs.append(over)
    return values, overs, full


def apply_moves(accounts: list[dict], moves: list[dict]) -> tuple[dict[str, float], float]:
    """Soldes après transferts, limités au solde de départ et à la place sous le plafond ; second résultat : somme déplacée."""
    bal, caps, moved = {a["key"]: a["balance"] for a in accounts}, {a["key"]: a["ceiling"] for a in accounts}, 0.0
    for m in moves:
        if m["source"] not in bal or m["target"] not in bal or m["source"] == m["target"]:
            continue
        x = min(m["amount"], max(0.0, bal[m["source"]]))
        if caps[m["target"]] is not None:
            x = min(x, max(0.0, caps[m["target"]] - bal[m["target"]]))
        bal[m["source"]] -= x
        bal[m["target"]] += x
        moved += x
    return bal, moved


def simulate(accounts: list[dict], years: int, moves: list[dict], crash_pct: float = 0, crash_year: int = 0,
             target: float | None = None, reserve: float | None = None) -> dict:
    """accounts : {key, type, balance, monthly, usual, rate, ceiling, share, added}. `usual` = versement habituel : il sert à la courbe
    « si je ne change rien » (mêmes taux, même chute, sans transfert ni compte ajouté)."""
    months, crash = 12 * years, {"crash_pct": crash_pct, "crash_month": 12 * crash_year if crash_pct else 0}
    bal, moved = apply_moves(accounts, moves)
    run = lambda a, start, monthly, **k: grow(start, monthly, a["rate"], months, a["ceiling"], a["share"], **(crash | k))
    sims = {a["key"]: run(a, bal[a["key"]], a["monthly"]) for a in accounts}
    base = [run(a, a["balance"], a["usual"]) for a in accounts if not a["added"]]
    total = [sum(s[0][m] + s[1][m] for s in sims.values()) for m in range(months + 1)]
    usual = [sum(s[0][m] + s[1][m] for s in base) for m in range(months + 1)]
    reached = lambda curve: next((m for m, v in enumerate(curve) if v >= target), None) if target else None

    compare = []
    for a in accounts:
        if a["type"] in ("courant", "immobilier"):
            continue
        def gain(**k):
            one, two = (run(a, bal[a["key"]], a["monthly"] + x, **k) for x in (0, EXTRA))
            return round(two[0][-1] + two[1][-1] - one[0][-1] - one[1][-1] - EXTRA * months)
        compare.append({"key": a["key"], "gain": gain(), "full": run(a, bal[a["key"]], a["monthly"] + EXTRA)[2]})
    compare.sort(key=lambda r: -r["gain"])

    liquid = sum(bal[a["key"]] for a in accounts if a["type"] in LIQUID)
    start, paid = sum(a["balance"] for a in accounts), sum(a["monthly"] for a in accounts) * months
    return {
        "start": round(start), "paid": round(paid), "final": round(total[-1]), "usual_final": round(usual[-1]),
        "usual_paid": round(sum(a["usual"] for a in accounts if not a["added"]) * months),
        "growth": round(total[-1] - start - paid), "moved": round(moved), "monthly": round(sum(a["monthly"] for a in accounts), 2),
        "points": [{"year": y, "usual": round(usual[12 * y]), "unplaced": round(sum(s[1][12 * y] for s in sims.values())),
                    "values": {k: round(s[0][12 * y]) for k, s in sims.items()}} for y in range(years + 1)],
        "accounts": {k: {"final": round(s[0][-1]), "full_month": s[2]} for k, s in sims.items()},
        "compare": compare, "extra": EXTRA, "reached": reached(total), "usual_reached": reached(usual),
        "reserve_gap": round(max(0.0, reserve - liquid)) if reserve else 0,
    }
