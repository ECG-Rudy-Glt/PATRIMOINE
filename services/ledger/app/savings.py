"""Épargne devinée d'après les virements des comptes courants : la DSP2 ne donne ni livrets, ni PEA, ni assurance-vie, mais
leurs versements se voient. Sert à proposer de les connecter ; les montants sont des mouvements, jamais un solde."""
import re

# (nature, libellé affiché, type de compte, motif) : le premier motif trouvé l'emporte
KINDS = [
    ("livret_a", "Livret A", "livret", r"\bLIVRET\s+A\b"),
    ("ldds", "LDDS", "livret", r"\bLDDS?\b"),
    ("lep", "LEP", "livret", r"\bLEP\b|\bEPARGNE POPULAIRE\b"),
    ("livret_jeune", "Livret Jeune", "livret", r"\bLIVRET\s+JEUNE\b"),
    ("pel", "PEL", "livret", r"\bPEL\b"),
    ("cel", "CEL", "livret", r"\bCEL\b"),
    ("pea", "PEA", "pea", r"\bPEA\b"),
    ("assurance_vie", "Assurance-vie", "assurance_vie", r"\bVIE\b|\bLINXEA\b|\bSPIRICA\b|\bSURAVENIR\b"),
    ("autre_livret", "Autre livret", "livret", r"\bLIVRET\b"),
]
UNKNOWN = ("inconnu", "Autre placement", None)


def kind_of(label: str | None) -> tuple:
    for code, name, type_, pattern in KINDS:
        if re.search(pattern, label or "", re.I):
            return code, name, type_
    return UNKNOWN


def detect(moves: list[dict], tracked: list[dict]) -> list[dict]:
    """moves : opérations d'épargne sans compte suivi en face {label, amount, booked_on}.
    tracked : comptes d'épargne déjà suivis {type, savings_kind} ; leurs natures ne sont plus proposées."""
    types = {a["type"] for a in tracked}
    livrets = {a["savings_kind"] for a in tracked if a["type"] == "livret"}
    out: dict[str, dict] = {}
    for m in moves:
        code, name, type_ = kind_of(m["label"])
        if type_ == "livret":
            # nature non renseignée sur un livret suivi : on ne peut pas exclure que ce soit celui-là
            known = code in livrets or None in livrets or (code == "autre_livret" and "autre" in livrets)
        else:
            known = type_ in types if type_ else bool(types)
        if known:
            continue
        g = out.setdefault(code, {"code": code, "label": name, "deposits": 0, "withdrawals": 0, "n": 0,
                                  "first": m["booked_on"], "last": m["booked_on"]})
        g["deposits" if m["amount"] < 0 else "withdrawals"] += abs(m["amount"])
        g["n"] += 1
        g["first"], g["last"] = min(g["first"], m["booked_on"]), max(g["last"], m["booked_on"])
    return sorted(out.values(), key=lambda g: (g["code"] == "inconnu", -g["n"]))


# ─── Argent mis de côté ─────────────────────────────────────────────────────
# Deux sources, jamais comptées deux fois : les opérations des comptes d'épargne qui en donnent (livrets), et pour les
# autres (PEA, assurance-vie) les virements vus depuis les comptes courants.

INTEREST = re.compile(r"\bINT[EÉ]R[EÉ]TS?\b|\bPRIME D.[EÉ]TAT\b", re.I)
DUPLICATE_DAYS = 10
MIN_BALANCE_MARGIN = 50


def _matches(account: dict, code: str, type_: str) -> bool:
    if account["type"] != type_:
        return False
    if type_ != "livret":
        return True
    return account["savings_kind"] == ("autre" if code == "autre_livret" else code)


def attribute(accounts: list[dict], own: list[dict], daily: list[dict]) -> list[dict]:
    """Mouvements d'épargne {account_id | None, code, label, day, amount, interest, transfer, inferred} ; amount > 0 = mis de côté.
    accounts : {id, type, savings_kind, balance}. own : opérations des comptes d'épargne {account_id, booked_on, amount, label,
    internal (vers un autre compte d'épargne)}. daily : virements d'épargne des comptes courants, sans compte suivi en face."""
    with_ops = {m["account_id"] for m in own}
    moves = [{"account_id": m["account_id"], "code": None, "label": m["label"], "day": m["booked_on"], "amount": m["amount"],
              "interest": bool(m["amount"] > 0 and INTEREST.search(m["label"] or "")), "transfer": m["internal"], "inferred": False, "own": True}
             for m in own]
    unknown, named = [], set()
    for m in daily:
        code, name, type_ = kind_of(m["label"])
        amount = -m["amount"]
        # l'autre côté existe mais n'a pas pu être apparié (date de valeur éloignée) : déjà compté par le compte d'épargne
        if any(o["amount"] == amount and not o["paired"] and abs((o["booked_on"] - m["booked_on"]).days) <= DUPLICATE_DAYS for o in own):
            continue
        mv = {"account_id": None, "code": code, "name": name, "label": m["label"], "day": m["booked_on"], "amount": amount,
              "interest": False, "transfer": False, "inferred": False, "own": False}
        if type_:
            cands = [a["id"] for a in accounts if _matches(a, code, type_) and a["id"] not in with_ops]
            if len(cands) == 1:
                mv["account_id"] = cands[0]
                named.add(cands[0])
        else:
            unknown.append(mv)
        moves.append(mv)
    # Destination non précisée par la banque : déduite s'il ne reste qu'un compte sans aucune opération pour l'expliquer,
    # et si son solde est compatible avec les sommes versées.
    left = [a for a in accounts if a["id"] not in with_ops and a["id"] not in named]
    net = sum(m["amount"] for m in unknown)
    if len(left) == 1 and net > 0 and net <= float(left[0]["balance"] or 0) * 1.25 + MIN_BALANCE_MARGIN:
        for m in unknown:
            m["account_id"], m["inferred"] = left[0]["id"], True
    return sorted(moves, key=lambda m: m["day"])


def bank_reading(row: dict | None) -> dict | None:
    """Relevé {day, cash, lines} recopié de la banque. `gain` = total des plus ou moins-values qu'elle affiche, None si elle n'en
    donne pas pour toutes les lignes : un total partiel serait faux."""
    if not row:
        return None
    num = lambda v: None if v is None else float(v)
    lines = [{"label": p.get("label"), "isin": p.get("isin"), **{k: num(p.get(k)) for k in ("quantity", "buying_price", "price", "value", "gain")}}
             for p in row["lines"]]
    gains = [p["gain"] for p in lines]
    return {"day": row["day"], "cash": num(row["cash"]), "gain": round(sum(gains), 2) if gains and None not in gains else None,
            "lines": sorted(lines, key=lambda p: -(p["value"] or 0))}


def earnings(stories: list[dict]) -> dict:
    """Ce que la banque annonce, sans rien estimer : plus-values affichées (et combien de placements en donnent une), intérêts versés."""
    invested = [a for a in stories if a["type"] != "livret"]
    gains = [a["bank"]["gain"] for a in invested if a["bank"] and a["bank"]["gain"] is not None]
    interest = [a["interest"] for a in stories if a["interest"] is not None]
    return {"gain": round(sum(gains), 2) if gains else None, "gain_accounts": len(gains), "invested_accounts": len(invested),
            "interest": round(sum(interest), 2) if interest else None}


def account_story(account: dict, moves: list[dict], values: list[dict], reading: dict | None = None) -> dict:
    """Vie d'un compte : versé, retiré, intérêts versés, relevé de la banque, et courbe {day, value, paid}. values : soldes
    {day, balance, estimated} triés. `paid` = solde d'ouverture + versements nets. Aucun gain n'est déduit de ces montants :
    un versement inconnu passerait pour un gain."""
    moves = [m for m in moves if m["account_id"] == account["id"]]
    paid = [m for m in moves if not m["interest"]]
    real = [v for v in values if not v["estimated"]]
    first, now = (real or values)[0], values[-1]
    deposits = sum(m["amount"] for m in paid if m["amount"] > 0)
    withdrawals = -sum(m["amount"] for m in paid if m["amount"] < 0)
    has_history = any(v["estimated"] for v in values)
    has_own = any(m["own"] for m in moves)
    if has_history:                         # livret : soldes passés recalculés par les opérations
        opening, start = values[0]["balance"], values[0]["day"]
    else:
        before = sum(m["amount"] for m in paid if m["day"] <= first["day"])
        raw = first["balance"] - before     # ce que le compte valait avant le premier versement connu
        start = min([m["day"] for m in paid] + [first["day"]])
        small = before > 0 and raw <= max(10, 0.05 * first["balance"])
        opening = 0 if small else raw
    days = sorted({v["day"] for v in values} | {m["day"] for m in paid} | {start})
    by_day = {v["day"]: v["balance"] for v in values}
    curve = []
    for d in days:
        p = opening + sum(m["amount"] for m in paid if m["day"] <= d and (not has_history or d >= start and m["day"] > start))
        curve.append({"day": d, "value": by_day.get(d), "paid": round(p, 2)})
    if len(curve) > 400:                    # plusieurs années de soldes quotidiens : un point sur n, dernier toujours gardé
        step = len(curve) // 200
        curve = [p for i, p in enumerate(curve) if (len(curve) - 1 - i) % step == 0]
    return {"balance": now["balance"], "deposits": round(deposits, 2), "withdrawals": round(withdrawals, 2),
            "net": round(deposits - withdrawals, 2), "bank": bank_reading(reading),
            # None : aucune opération connue, donc on ne sait pas si des intérêts ont été versés
            "interest": round(sum(m["amount"] for m in moves if m["interest"]), 2) if has_own else None,
            "opened": not has_history and opening == 0 and bool(paid), "since": start, "as_of": now["day"],
            "opening": round(opening, 2), "reconstructed": not has_history and bool(paid) and start < first["day"],
            "inferred": any(m["inferred"] for m in moves), "curve": curve,
            "events": [{"day": m["day"], "amount": m["amount"], "interest": m["interest"], "transfer": m["transfer"], "inferred": m["inferred"]}
                       for m in reversed(moves)][:8]}


def display_names(accounts: list[dict]) -> dict[int, str]:
    """Noms distincts et parlants : « Contrat N° 12 » -> « Assurance-vie · Contrat N° 12 », deux « Livret A » -> numérotés."""
    out: dict[int, str] = {}
    for a in accounts:
        name = a["name"]
        if a["type"] == "assurance_vie" and not re.search(r"\bVIE\b", name, re.I):
            name = f"Assurance-vie · {name}"
        n = sum(1 for v in out.values() if v == name or v.startswith(f"{name} n°"))
        out[a["id"]] = f"{name} n°{n + 1}" if n else name
    return out


def past_correction(story: dict, day, first_day, first_balance: float) -> float:
    """Avant son premier solde, un compte est supposé constant dans l'historique du patrimoine ; quand ses versements sont
    connus, écart entre sa valeur reconstituée et cette constante. Sinon un versement passe pour une perte du patrimoine."""
    if not story["reconstructed"] or day >= first_day:
        return 0.0
    paid = story["opening"]
    for p in story["curve"]:
        if p["day"] > day:
            break
        paid = p["paid"]
    return paid - first_balance


def by_cycle(moves: list[dict], cycles: list[dict], names: dict[int, str]) -> list[dict]:
    """Net mis de côté par cycle et par destination. cycles : {cycle, starts, ends, complete}. Ni intérêts (non versés), ni
    virements entre comptes d'épargne (rien de plus mis de côté)."""
    out, total = [], 0
    for c in cycles:
        row = {**c, "deposits": 0, "withdrawals": 0, "by": {}}
        for m in moves:
            if m["interest"] or m["transfer"] or not c["starts"] <= m["day"] <= c["ends"]:
                continue
            row["deposits" if m["amount"] > 0 else "withdrawals"] += abs(m["amount"])
            key = names.get(m["account_id"]) or m.get("name") or "Autre placement"
            row["by"][key] = round(row["by"].get(key, 0) + m["amount"], 2)
        row["net"] = round(row["deposits"] - row["withdrawals"], 2)
        total += row["net"]
        row["total"] = round(total, 2)
        out.append(row)
    return out


def usual_deposits(moves: list[dict], cycles: list[dict], last: int = 3) -> dict[int, float]:
    """Versement régulier par compte : le plus petit net des derniers cycles complets, jamais négatif. Un gros virement ponctuel
    n'en fait donc pas une habitude."""
    full = [c for c in cycles if c["complete"]][-last:]
    ids = {m["account_id"] for m in moves if m["account_id"] is not None}
    net = lambda a, c: sum(m["amount"] for m in moves if m["account_id"] == a and not m["interest"] and not m["transfer"] and c["starts"] <= m["day"] <= c["ends"])
    return {a: round(max(0, min(net(a, c) for c in full)), 2) for a in ids} if full else {}
