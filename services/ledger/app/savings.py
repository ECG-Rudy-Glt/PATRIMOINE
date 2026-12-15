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
