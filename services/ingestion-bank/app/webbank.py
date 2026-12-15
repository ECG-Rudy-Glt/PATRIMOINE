"""Livrets, PEL, LEP, PER, assurance-vie, PEA et comptes-titres lus sur le site de la banque (L11, lot 2).

La DSP2 (Enable Banking) ne donne que les comptes courants. Les conteneurs de connexion de Picsou
(images publiées, non modifiées, version épinglée dans docker-compose.yml, profil « sites ») lisent le reste sur le site.
Deux familles de connexion, décrites dans BANKS (rien d'autre à coder pour ajouter une banque du même type) :
  - « keypad » : identifiant, clavier virtuel de la banque (positions cliquées), validation dans l'appli ou code SMS
    (Caisse d'Epargne, Banque Populaire, BNP Paribas, Hello bank!, La Banque Postale) ;
  - « password » : identifiant + mot de passe, puis validation dans l'appli ou code reçu
    (Crédit Mutuel, CIC, BoursoBank, Fortuneo, Bourse Direct).
Les comptes courants restent lus par Enable Banking ; cartes et prêts sont ignorés ici.

Sécurité : mot de passe, chiffres du clavier et codes ne font que transiter (jamais en base ni dans les journaux) ;
seule la session du site (cookies) est gardée, chiffrée avec BANK_WEB_KEY (Fernet). Les connecteurs exigent la clé
partagée APP_SIDECAR_API_KEY et ne sont joignables que sur le réseau interne de docker compose (aucun port publié).
"""
import logging
import os
import socket
import threading
import time
from datetime import date
from decimal import Decimal
from urllib.parse import urlsplit

import httpx
from cryptography.fernet import Fernet, InvalidToken
from psycopg.types.json import Jsonb

from . import store

log = logging.getLogger("bank.web")
LEDGER = os.environ.get("LEDGER_URL", "http://ledger:8000")
KEY_HEADER = "X-Picsou-Sidecar-Key"
INVEST_TYPES = ("pea", "cto", "assurance_vie", "per")
SOURCE = "site"   # accounts.source des comptes lus sur le site de la banque

LOGIN = {"name": "login", "label": "Identifiant", "kind": "text"}
PASSWORD = {"name": "password", "label": "Mot de passe", "kind": "password"}
REGIONS = [  # Banque Populaire : l'établissement régional (codes du connecteur)
    ("ALSACE_LORRAINE_CHAMPAGNE", "Alsace Lorraine Champagne"), ("AQUITAINE_CENTRE_ATLANTIQUE", "Aquitaine Centre Atlantique"),
    ("AUVERGNE_RHONE_ALPES", "Auvergne Rhône-Alpes"), ("BOURGOGNE_FRANCHE_COMTE", "Bourgogne Franche-Comté"),
    ("BRED", "BRED"), ("GRAND_OUEST", "Grand Ouest"), ("MEDITERRANEE", "Méditerranée"), ("NORD", "Nord"),
    ("OCCITANE", "Occitane"), ("RIVES_DE_PARIS", "Rives de Paris"), ("SUD", "Sud"), ("VAL_DE_FRANCE", "Val de France"),
]


def _bank(label: str, *, flow: str, what: str, fields: list, params: dict, url: str, institution: str | None = None,
          payload: dict | None = None, extra: dict | None = None, accounts_path: str = "/accounts",
          previous_state: bool = False) -> dict:
    """flow : « keypad » ou « password ». params : champ de l'écran -> paramètre du connecteur à l'initiation.
    payload : ajouté à tous les appels (le connecteur CIC/Crédit Mutuel choisit la banque par `bank`) ;
    extra : ajouté à l'initiation seulement (BNP / Hello bank! : `brand`)."""
    return {"label": label, "institution": institution or label, "flow": flow, "what": what, "fields": fields,
            "params": params, "url": url, "payload": payload or {}, "extra": extra or {}, "accounts_path": accounts_path,
            "previous_state": previous_state}


def _url(key: str, default: str) -> str:
    return os.environ.get(key, default)


BANKS = {
    "caisse_epargne": _bank(
        "Caisse d'Epargne", flow="keypad", what="Livrets, PEL, LEP, PER et assurance-vie, avec les opérations des livrets.",
        fields=[{"name": "login", "label": "Identifiant client (chiffres)", "kind": "digits"}], params={"login": "customerId"},
        institution=os.environ.get("CE_INSTITUTION", "Caisse d'Epargne"), url=_url("CE_CONNECTEUR_URL", "http://connecteur-ce:8001")),
    "banque_populaire": _bank(
        "Banque Populaire", flow="keypad", what="Livrets, PEL, LEP, PER et assurance-vie.",
        fields=[{"name": "region", "label": "Banque Populaire", "kind": "select",
                 "options": [{"value": v, "label": t} for v, t in REGIONS]},
                {"name": "login", "label": "Identifiant client", "kind": "text"}],
        params={"login": "customerId", "region": "region"}, url=_url("BP_CONNECTEUR_URL", "http://connecteur-bp:8001")),
    "bnp": _bank(
        "BNP Paribas", flow="keypad", what="Livrets, PEL, PEA, compte-titres et assurance-vie.",
        fields=[{"name": "login", "label": "Numéro client (7 à 10 chiffres)", "kind": "digits"}], params={"login": "customerId"},
        extra={"brand": "bnp"}, url=_url("BNP_CONNECTEUR_URL", "http://connecteur-bnp:8001")),
    "hellobank": _bank(
        "Hello bank!", flow="keypad", what="Livrets, PEA, compte-titres et assurance-vie.",
        fields=[{"name": "login", "label": "Numéro client (7 à 10 chiffres)", "kind": "digits"}], params={"login": "customerId"},
        extra={"brand": "hellobank"}, institution="Hello bank!", url=_url("BNP_CONNECTEUR_URL", "http://connecteur-bnp:8001")),
    "la_banque_postale": _bank(
        "La Banque Postale", flow="keypad", what="Livret A, LDDS, LEP, PEL et autres livrets.",
        fields=[{"name": "login", "label": "Identifiant", "kind": "text"}], params={"login": "customerId"},
        url=_url("LBP_CONNECTEUR_URL", "http://connecteur-lbp:8001")),
    "credit_mutuel": _bank(
        "Crédit Mutuel", flow="password", what="Livrets (solde seulement).", fields=[LOGIN, PASSWORD],
        params={"login": "login", "password": "password"}, payload={"bank": "CREDIT_MUTUEL"}, accounts_path="/accounts/listing",
        previous_state=True, institution=os.environ.get("CM_INSTITUTION", "Crédit Mutuel"),
        url=_url("CM_CONNECTEUR_URL", "http://connecteur-cm:8001")),
    "cic": _bank(
        "CIC", flow="password", what="Livrets (solde seulement).", fields=[LOGIN, PASSWORD],
        params={"login": "login", "password": "password"}, payload={"bank": "CIC"}, accounts_path="/accounts/listing",
        previous_state=True, url=_url("CM_CONNECTEUR_URL", "http://connecteur-cm:8001")),
    "boursobank": _bank(
        "BoursoBank", flow="password", what="Livrets, PEA, compte-titres, assurance-vie et PER.",
        fields=[{"name": "login", "label": "Identifiant client", "kind": "text"}, PASSWORD],
        params={"login": "customerId", "password": "password"}, institution=os.environ.get("BOURSO_INSTITUTION", "Boursorama Banque"),
        url=_url("BOURSO_CONNECTEUR_URL", "http://connecteur-bourso:8001")),
    "fortuneo": _bank(
        "Fortuneo", flow="password", what="Livrets, PEA et compte-titres.", fields=[LOGIN, PASSWORD],
        params={"login": "login", "password": "password"}, url=_url("FORTUNEO_CONNECTEUR_URL", "http://connecteur-fortuneo:8001")),
    "bourse_direct": _bank(
        "Bourse Direct", flow="password", what="PEA et compte-titres.", fields=[LOGIN, PASSWORD],
        params={"login": "login", "password": "password"}, url=_url("BOURSE_DIRECT_CONNECTEUR_URL", "http://connecteur-bourse-direct:8001")),
}
# Nature renvoyée par le connecteur -> (accounts.type, accounts.savings_kind) ; absent = non importé
KINDS = {
    "LIVRET_A": ("livret", "livret_a"), "LDDS": ("livret", "ldds"), "LEP": ("livret", "lep"),
    "LIVRET_JEUNE": ("livret", "livret_jeune"), "PEL": ("livret", "pel"), "CEL": ("livret", "cel"),
    "SAVINGS": ("livret", "autre"), "CSL": ("livret", "autre"), "PER": ("per", None), "ASSURANCE_VIE": ("assurance_vie", None),
    "PEA": ("pea", None), "COMPTE_TITRES": ("cto", None),
}
SKIPPED = {"CURRENT_ACCOUNT", "CHECKING", "CARD", "LOAN"}   # courants via Enable Banking ; cartes et prêts hors champ


class WebBankError(Exception):
    """Erreur présentable à l'utilisateur ; expired = la banque a refusé la session (il faut se reconnecter)."""

    def __init__(self, message: str, expired: bool = False, status: int = 502):
        super().__init__(message)
        self.expired, self.status = expired, status


# ─── Chiffrement de la session ──────────────────────────────────────────────

def _fernet() -> Fernet:
    key = os.environ.get("BANK_WEB_KEY", "")
    if not key:
        raise WebBankError("Clé BANK_WEB_KEY absente : connexion aux sites des banques désactivée.", status=503)
    return Fernet(key.encode())


def seal(state: str) -> str:
    return _fernet().encrypt(state.encode()).decode()


def unseal(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        raise WebBankError("Session illisible (clé changée ?) : se reconnecter.", expired=True)


# ─── Appels aux connecteurs ─────────────────────────────────────────────────

def installed(bank: str) -> bool:
    """Le conteneur connecteur répond-il ? Sans lui, la banque n'est pas proposée à l'écran."""
    url = urlsplit(BANKS[bank]["url"])
    try:
        socket.create_connection((url.hostname, url.port or 80), timeout=0.5).close()
        return True
    except OSError:
        return False


def _client(bank: str, timeout: float = 60) -> httpx.Client:
    key = os.environ.get("APP_SIDECAR_API_KEY", "")
    if not key:
        raise WebBankError("Clé APP_SIDECAR_API_KEY absente : connecteurs injoignables.", status=503)
    return httpx.Client(base_url=BANKS[bank]["url"], headers={KEY_HEADER: key}, timeout=timeout)


def initiate_body(bank: str, values: dict) -> dict:
    """Valeurs saisies à l'écran -> corps de /initiate du connecteur. Refuse un champ manquant ou mal formé."""
    cfg = BANKS[bank]
    body = {}
    for f in cfg["fields"]:
        v = str(values.get(f["name"]) or "").strip() if f["kind"] != "password" else str(values.get(f["name"]) or "")
        if not v or len(v) > 100:
            raise WebBankError(f"{f['label']} : champ requis.", status=422)
        if f["kind"] == "digits" and not (v.isdigit() and len(v) <= 20):
            raise WebBankError(f"{f['label']} : des chiffres uniquement.", status=422)
        if f["kind"] == "select" and v not in {o["value"] for o in f["options"]}:
            raise WebBankError(f"{f['label']} : choix inconnu.", status=422)
        body[cfg["params"][f["name"]]] = v
    return body | cfg["extra"]


MESSAGES = {
    "SESSION_EXPIRED": "La banque a fermé la session : se reconnecter.",
    "INVALID_CREDENTIALS": "Identifiant ou mot de passe refusé par la banque.",
    "INVALID_POSITIONS": "Code incomplet ou invalide sur le clavier.",
    "PROCESS_EXPIRED": "Délai dépassé : recommencer la connexion.",
    "UNKNOWN_PROCESS": "Délai dépassé : recommencer la connexion.",
    "MFA_TIMEOUT": "Validation non reçue à temps sur le téléphone : recommencer.",
    "MFA_REJECTED": "Validation refusée sur le téléphone.",
    "INVALID_OTP": "Code invalide.",
    "KEYPAD_CHANGED": "Le clavier de la banque a changé : recommencer.",
    "AUTH_ATTEMPT_EXPIRED": "Délai dépassé : recommencer la connexion.",
    "APP_VALIDATION_TIMEOUT": "Validation non reçue à temps sur le téléphone : recommencer.",
    "FRAUD_ACK_REQUIRED": "La banque demande d'abord d'accepter son avis de prévention de la fraude sur son site.",
    "UPSTREAM_FORMAT_CHANGED": "Le site de la banque a changé : le connecteur doit être mis à jour.",
    "UPSTREAM_UNAVAILABLE": "Le site de la banque est indisponible, réessayer plus tard.",
    "BANK_FLOW_UNVERIFIED": "Connexion à cette banque pas encore validée par le connecteur.",
    "TOO_MANY_PENDING": "Trop de connexions en cours : patienter quelques minutes.",
    "MFA_TYPE_UNSUPPORTED": "Ce type de validation n'est pas pris en charge.",
}


def call(bank: str, path: str, body: dict, timeout: float = 60) -> dict | list:
    """POST vers un connecteur ; ses codes d'erreur (`detail`) deviennent des messages en français.
    Le corps (identifiants, chiffres, session) n'est jamais journalisé."""
    try:
        with _client(bank, timeout) as c:
            r = c.post(path, json={**body, **BANKS[bank]["payload"]})
    except httpx.TimeoutException:
        raise WebBankError(f"{BANKS[bank]['label']} : pas de réponse du connecteur à temps.")
    except httpx.HTTPError as e:
        raise WebBankError(f"{BANKS[bank]['label']} : connecteur injoignable ({type(e).__name__}).")
    if r.is_success:
        return r.json()
    try:
        code = str(r.json().get("detail") or "")
    except ValueError:
        code = ""
    code = code if code.replace("_", "").isalnum() else ""   # jamais de texte libre venu de la banque
    log.warning("%s %s : HTTP %s %s", bank, path, r.status_code, code)
    msg = MESSAGES.get(code) or f"{BANKS[bank]['label']} : échec ({code or f'HTTP {r.status_code}'})."
    raise WebBankError(msg, expired=code == "SESSION_EXPIRED", status=409 if code == "SESSION_EXPIRED" else 502)


# ─── Correspondance avec le ledger ──────────────────────────────────────────

def reading(a: dict) -> dict | None:
    """Relevé d'un placement tel que la banque l'affiche. Aucun calcul : une valeur absente reste None.
    None si le connecteur ne lit pas les lignes de ce compte."""
    if a.get("positions") is None:
        return None
    num = lambda v: None if v is None else str(v)
    return {"cash": num(a.get("cashBalance")), "lines": [
        {"label": " ".join((p.get("label") or p.get("symbol") or "").split()) or None, "isin": p.get("isin") or None,
         "quantity": num(p.get("quantity")), "buying_price": num(p.get("buyingPriceEur")), "price": num(p.get("currentPrice")),
         "value": num(p.get("currentValueEur")), "gain": num(p.get("pnlEur"))} for p in a["positions"]]}


def to_imports(bank: str, payload) -> tuple[list[dict], int]:
    """Réponse de /accounts (CE : {accounts, unsupported} ; CM : {accounts, categoriesRead}) -> comptes à importer.
    Renvoie (comptes, nombre de contrats ignorés)."""
    accounts = payload.get("accounts", []) if isinstance(payload, dict) else payload
    ignored = len(payload.get("unsupported") or []) if isinstance(payload, dict) else 0
    if isinstance(payload, dict):      # comptes d'autres banques agrégés par BoursoBank (THIRD_PARTY) : hors sujet
        ignored += sum(1 for x in payload.get("skipped") or [] if x.get("kind") != "THIRD_PARTY")
    out = []
    for a in accounts:
        kind = a.get("kind") or a.get("type")
        if kind in SKIPPED:
            continue
        if kind not in KINDS:
            ignored += 1
            continue
        if (a.get("currency") or "EUR") != "EUR":
            ignored += 1
            continue
        type_, savings = KINDS[kind]
        balance = Decimal(str(a.get("balance") if a.get("balance") is not None else a.get("balanceEur")))
        txs = [{"external_id": t["externalId"], "booked_on": t["date"], "amount": str(t["amount"]),
                "label": " ".join((t.get("label") or t.get("description") or "").split()) or None}
               for t in a.get("transactions") or [] if (t.get("currency") or "EUR") == "EUR"]
        out.append({"external_id": f"{SOURCE}:{bank}:{a['externalId']}", "kind": kind, "type": type_,
                    "savings_kind": savings, "name": (a.get("name") or "").strip() or kind.replace("_", " ").title(),
                    "balance": balance, "transactions": txs, "reading": reading(a) if type_ in INVEST_TYPES else None})
    return out, ignored


def link_existing(c, institution: str, imports: list[dict]) -> int:
    """Un compte déjà saisi à la main (même banque, même nature, seul candidat) reprend l'identifiant du site :
    son historique de soldes est conservé. Renvoie le nombre de comptes repris."""
    known = {r["external_id"] for r in c.execute(
        "SELECT external_id FROM accounts WHERE external_id = ANY(%s)", ([i["external_id"] for i in imports],)).fetchall()}
    linked, taken = 0, set()
    for i in imports:
        if i["external_id"] in known:
            continue
        rows = c.execute(
            """SELECT id FROM accounts WHERE active AND source = 'manuel' AND institution = %s AND type = %s::account_type
                 AND savings_kind IS NOT DISTINCT FROM %s AND NOT (id = ANY(%s))""",
            (institution, i["type"], i["savings_kind"], list(taken))).fetchall()
        # même nature en double (deux Livrets A dans la banque, deux PER) : ambigu, on crée un compte
        same = [x for x in imports if (x["type"], x["savings_kind"]) == (i["type"], i["savings_kind"])]
        if len(rows) == 1 and len(same) == 1:
            c.execute("UPDATE accounts SET external_id = %s, source = %s WHERE id = %s",
                      (i["external_id"], SOURCE, rows[0]["id"]))
            taken.add(rows[0]["id"])
            linked += 1
    return linked


def import_accounts(bank: str, payload, holders: dict) -> dict:
    imports, ignored = to_imports(bank, payload)
    institution = BANKS[bank]["institution"]
    today = date.today().isoformat()
    with store.connect() as c:
        linked = link_existing(c, institution, imports)
    seen = []
    with httpx.Client(base_url=LEDGER, timeout=60) as lg, store.connect() as c:
        for i in imports:
            acc = lg.put("/accounts/sync", json={
                "external_id": i["external_id"], "source": SOURCE, "institution": institution, "name": i["name"],
                "type": i["type"], "currency": "EUR", "balance": str(i["balance"]), "day": today,
            }).raise_for_status().json()
            if i["savings_kind"]:
                c.execute("UPDATE accounts SET savings_kind = COALESCE(savings_kind, %s) WHERE id = %s",
                          (i["savings_kind"], acc["id"]))
            store.apply_holders(c, acc["id"], holders)
            if i["reading"]:
                c.execute("""INSERT INTO bank_readings (account_id, day, cash, lines) VALUES (%s, %s, %s, %s)
                             ON CONFLICT (account_id, day) DO UPDATE SET cash = EXCLUDED.cash, lines = EXCLUDED.lines""",
                          (acc["id"], today, i["reading"]["cash"], Jsonb(i["reading"]["lines"])))
            if i["transactions"]:
                lg.post(f"/accounts/{i['external_id']}/transactions", json=i["transactions"]).raise_for_status()
            seen.append({"external_id": i["external_id"], "name": i["name"], "kind": i["kind"]})
    return {"accounts": seen, "ignored": ignored, "linked": linked}


# ─── Connexion et synchro ───────────────────────────────────────────────────

PENDING_TTL = 600
_pending: dict[str, dict] = {}       # processId -> {bank, holders, t}
_status: dict[str, dict] = {}        # bank -> {state: validation|synchro|ok|erreur, message, t}
_lock = threading.Lock()


def remember(process_id: str, bank: str, holders: dict):
    with _lock:
        now = time.time()
        for k in [k for k, v in _pending.items() if now - v["t"] > PENDING_TTL]:
            del _pending[k]
        _pending[process_id] = {"bank": bank, "holders": holders, "t": now}


def take(process_id: str, bank: str) -> dict:
    with _lock:
        p = _pending.get(process_id)
        if not p or p["bank"] != bank or time.time() - p["t"] > PENDING_TTL:
            raise WebBankError("Connexion inconnue ou expirée : recommencer.", status=410)
        return p


def set_status(bank: str, state: str, message: str = ""):
    _status[bank] = {"state": state, "message": message, "t": time.time()}


def status(bank: str) -> dict | None:
    s = _status.get(bank)
    return s if s and time.time() - s["t"] < 3600 else None


def save_session(bank: str, state: str, holders: dict):
    with store.connect() as c:
        c.execute(
            """INSERT INTO bank_web_sessions (bank, session_enc, holders, connected_at, last_error)
               VALUES (%s, %s, %s, now(), NULL)
               ON CONFLICT (bank) DO UPDATE SET session_enc = EXCLUDED.session_enc, connected_at = now(), last_error = NULL,
                 holders = CASE WHEN EXCLUDED.holders = '{}'::jsonb THEN bank_web_sessions.holders ELSE EXCLUDED.holders END""",
            (bank, seal(state), Jsonb(holders)))


def stored_session(c, bank: str) -> dict:
    row = c.execute("SELECT * FROM bank_web_sessions WHERE bank = %s", (bank,)).fetchone()
    if not row or not row["session_enc"]:
        raise WebBankError(f"{BANKS[bank]['label']} : pas de connexion active, se connecter d'abord.", expired=True, status=409)
    return row


def previous_state(bank: str) -> str | None:
    """Session précédente (Crédit Mutuel : ses cookies portent l'appareil reconnu, 90 jours)."""
    with store.connect() as c:
        row = c.execute("SELECT session_enc FROM bank_web_sessions WHERE bank = %s", (bank,)).fetchone()
    if not row or not row["session_enc"]:
        return None
    try:
        return unseal(row["session_enc"])
    except WebBankError:
        return None


def sync(bank: str) -> dict:
    """Lit les comptes avec la session gardée et les écrit dans le ledger. Session refusée -> effacée."""
    with store.connect() as c:
        row = stored_session(c, bank)
    state = unseal(row["session_enc"])
    path = BANKS[bank]["accounts_path"]
    try:
        payload = call(bank, path, {"sessionState": state}, timeout=300)
        res = import_accounts(bank, payload, row["holders"] or {})
    except WebBankError as e:
        with store.connect() as c:
            c.execute("UPDATE bank_web_sessions SET last_error = %s, session_enc = CASE WHEN %s THEN NULL ELSE session_enc END "
                      "WHERE bank = %s", (str(e), e.expired, bank))
        raise
    except httpx.HTTPError as e:
        with store.connect() as c:
            c.execute("UPDATE bank_web_sessions SET last_error = %s WHERE bank = %s",
                      (f"Écriture dans le ledger impossible ({type(e).__name__})", bank))
        raise WebBankError("Écriture dans le ledger impossible.")
    with store.connect() as c:
        c.execute("""UPDATE bank_web_sessions SET accounts = %s, unsupported = %s, last_sync_at = now(), last_error = NULL
                     WHERE bank = %s""", (Jsonb(res["accounts"]), res["ignored"], bank))
    return res


def finish_in_background(bank: str, process_id: str, code: str | None, sync_lock: threading.Lock):
    """Attend la validation sur le téléphone (jusqu'à ~150 s), garde la session puis synchronise."""
    p = take(process_id, bank)

    def run():
        set_status(bank, "validation", "Validez la connexion sur votre téléphone.")
        try:
            body = {"processId": process_id} | ({"code": code} if code else {})
            state = call(bank, "/complete", body, timeout=200)["sessionState"]
            save_session(bank, state, p["holders"])
            set_status(bank, "synchro", "Connexion validée, lecture des comptes…")
            with sync_lock:
                res = sync(bank)
            set_status(bank, "ok", summary(res))
        except WebBankError as e:
            set_status(bank, "erreur", str(e))
        except Exception as e:  # jamais de détail (peut contenir des données bancaires)
            log.warning("%s : fin de connexion en échec (%s)", bank, type(e).__name__)
            set_status(bank, "erreur", "Erreur inattendue pendant la connexion.")
        finally:
            with _lock:
                _pending.pop(process_id, None)

    threading.Thread(target=run, daemon=True).start()


def summary(res: dict) -> str:
    n = len(res["accounts"])
    parts = [f"{n} compte{'s' if n > 1 else ''} à jour"]
    if res["linked"]:
        parts.append(f"{res['linked']} saisi{'s' if res['linked'] > 1 else ''} à la main repris")
    if res["ignored"]:
        parts.append(f"{res['ignored']} contrat{'s' if res['ignored'] > 1 else ''} non pris en charge (PEA, assurances…)")
    return " · ".join(parts) + "."
