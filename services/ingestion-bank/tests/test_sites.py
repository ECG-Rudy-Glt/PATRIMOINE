"""Comptes lus sur le site des banques (connecteurs de Picsou) : fonctions pures, sans réseau ni base.
Lancer depuis services/ingestion-bank : python -m unittest discover tests"""
import os
import unittest
from decimal import Decimal

from cryptography.fernet import Fernet

os.environ.setdefault("EB_APP_ID", "test")
from app import webbank as wb  # noqa: E402

# Réponse de caisse-epargne-auth (format du README du connecteur, valeurs inventées)
CE = {"accounts": [
    {"externalId": "1001", "kind": "CURRENT_ACCOUNT", "name": "Compte de dépôt", "balance": "812.10", "currency": "EUR", "transactions": []},
    {"externalId": "1002", "kind": "LIVRET_A", "name": "Livret A", "balance": "2400.00", "currency": "EUR",
     "transactions": [{"externalId": "9001", "date": "2026-11-03", "amount": "50", "currency": "EUR", "label": "VIR  PERMANENT"}]},
    {"externalId": "contract:42", "kind": "PER", "name": None, "balance": "1500.5", "currency": "EUR", "transactions": []},
    {"externalId": "contract:43", "kind": "LOAN", "name": "Prêt", "balance": "-9000", "currency": "EUR", "transactions": []},
    {"externalId": "2001", "kind": "CARD", "name": "Carte", "balance": "-40", "currency": "EUR", "transactions": []},
], "unsupported": [{"externalId": "1003", "familyCode": "7", "subFamilyCode": None}], "unavailable": []}

# Réponse de cic-auth /accounts/listing (site Crédit Mutuel)
CM = {"accounts": [
    {"externalId": "cic_1", "name": "COMPTE CHEQUES", "type": "CHECKING", "balanceEur": "100.00", "snapshotComplete": True},
    {"externalId": "cic_2", "name": "LIVRET BLEU", "type": "LIVRET_A", "balanceEur": "3000.00", "snapshotComplete": True},
    {"externalId": "cic_3", "name": "LIVRET JEUNE", "type": "LIVRET_JEUNE", "balanceEur": "1600", "snapshotComplete": True},
    {"externalId": "cic_4", "name": "LIVRET FIDELITE", "type": "SAVINGS", "balanceEur": "10", "snapshotComplete": True},
], "categoriesRead": ["CHECKING", "SAVINGS"]}


class ImportTest(unittest.TestCase):
    def test_caisse_epargne_livrets_et_per_courant_carte_pret_ignores(self):
        out, ignored = wb.to_imports("caisse_epargne", CE)
        self.assertEqual([(i["external_id"], i["type"], i["savings_kind"]) for i in out],
                         [("site:caisse_epargne:1002", "livret", "livret_a"), ("site:caisse_epargne:contract:42", "per", None)])
        self.assertEqual(ignored, 1)                                  # le contrat « unsupported »
        self.assertEqual(out[0]["balance"], Decimal("2400.00"))
        self.assertEqual(out[0]["transactions"],
                         [{"external_id": "9001", "booked_on": "2026-11-03", "amount": "50", "label": "VIR PERMANENT"}])
        self.assertEqual(out[1]["name"], "Per")                       # nom absent : nature

    def test_credit_mutuel_livrets_seulement(self):
        out, ignored = wb.to_imports("credit_mutuel", CM)
        self.assertEqual([(i["external_id"], i["savings_kind"], i["balance"]) for i in out],
                         [("site:credit_mutuel:cic_2", "livret_a", Decimal("3000.00")),
                          ("site:credit_mutuel:cic_3", "livret_jeune", Decimal("1600")),
                          ("site:credit_mutuel:cic_4", "autre", Decimal("10"))])
        self.assertEqual(ignored, 0)
        self.assertTrue(all(i["transactions"] == [] for i in out))

    def test_nature_inconnue_ou_devise_etrangere_comptees_ignorees(self):
        out, ignored = wb.to_imports("caisse_epargne", {"accounts": [
            {"externalId": "1", "kind": "TRUC_INCONNU", "balance": "1", "currency": "EUR"},
            {"externalId": "2", "kind": "LIVRET_A", "balance": "1", "currency": "USD"}], "unsupported": []})
        self.assertEqual((out, ignored), ([], 2))


# Réponses de bourso-auth (liste/objet AccountPayload) et lbp-auth (format du README des connecteurs)
BOURSO = {"accounts": [
    {"externalId": "b1", "name": "Compte courant", "type": "CHECKING", "balanceEur": "50", "positions": [], "snapshotComplete": True},
    {"externalId": "b2", "name": "PEA", "type": "PEA", "balanceEur": "12500.40", "cashBalance": "100", "positions": [], "snapshotComplete": True},
    {"externalId": "b3", "name": "Assurance-vie", "type": "ASSURANCE_VIE", "balanceEur": "8000", "positions": [], "snapshotComplete": True},
    {"externalId": "b4", "name": "CTO", "type": "COMPTE_TITRES", "balanceEur": "900", "positions": [], "snapshotComplete": True},
    {"externalId": "b5", "name": "PEL", "type": "PEL", "balanceEur": "15000", "positions": [], "snapshotComplete": True},
], "skipped": []}
LBP = {"accounts": [
    {"externalId": "p1", "kind": "CURRENT_ACCOUNT", "name": "CCP", "balance": "10", "currency": "EUR", "transactions": []},
    {"externalId": "p2", "kind": "CSL", "name": "Compte sur livret", "balance": "300", "currency": "EUR", "transactions": []},
    {"externalId": "p3", "kind": "LEP", "name": "LEP", "balance": "7000", "currency": "EUR", "transactions": []},
], "unsupported": []}
FORTUNEO = [  # liste nue (fortuneo-auth, bourse-direct-auth)
    {"externalId": "f1", "name": "PEA Fortuneo", "type": "PEA", "balanceEur": "4000", "cashBalance": "5", "positions": [], "snapshotComplete": True},
    {"externalId": "f2", "name": "Compte", "type": "CHECKING", "balanceEur": "1", "cashBalance": "1", "positions": [], "snapshotComplete": True},
]


class NouvellesBanquesTest(unittest.TestCase):
    def test_bourso_pea_cto_assurance_vie_pel(self):
        out, ignored = wb.to_imports("boursobank", BOURSO)
        self.assertEqual([(i["type"], i["savings_kind"], i["balance"]) for i in out],
                         [("pea", None, Decimal("12500.40")), ("assurance_vie", None, Decimal("8000")),
                          ("cto", None, Decimal("900")), ("livret", "pel", Decimal("15000"))])
        self.assertEqual(ignored, 0)

    def test_releve_recopie_sans_calcul(self):
        pos = {"isin": "FR0000000001", "symbol": "X", "label": "Fonds  Exemple", "quantity": "2", "buyingPriceEur": "10", "currentPrice": "12",
               "currentValueEur": "24", "pnlEur": "3.90"}
        acc = {"externalId": "r1", "name": "PEA", "type": "PEA", "balanceEur": "30", "cashBalance": "6"}
        out, _ = wb.to_imports("boursobank", [{**acc, "positions": [pos, {"label": "Sans gain", "currentValueEur": "0"}]}, {**acc, "type": "PEL", "positions": []}, acc])
        r = out[0]["reading"]
        self.assertEqual((r["cash"], r["lines"][0]["label"], r["lines"][0]["gain"]), ("6", "Fonds Exemple", "3.90"))   # 3,90 affiché, pas 2 x (12 - 10)
        self.assertIsNone(r["lines"][1]["gain"])                       # non donné : jamais déduit
        self.assertEqual([i["reading"] for i in out[1:]], [None, None])   # livret ; connecteur qui ne lit pas les lignes

    def test_bourso_libelles_et_comptes_non_lus(self):
        out, ignored = wb.to_imports("boursobank", {"accounts": [
            {"externalId": "b6", "name": "Livret A", "type": "LIVRET_A", "balanceEur": "100",
             "transactions": [{"externalId": "t1", "date": "2026-11-05", "amount": "25", "description": "VIR  EPARGNE"}]}],
            "skipped": [{"kind": "THIRD_PARTY", "reason": "OTHER_BANK"}, {"kind": "PER_UNREADABLE", "reason": "FORMAT"}]})
        self.assertEqual(out[0]["transactions"][0]["label"], "VIR EPARGNE")
        self.assertEqual(ignored, 1)                                  # le PER illisible, pas le compte d'une autre banque

    def test_banque_postale_csl_et_lep(self):
        out, _ = wb.to_imports("la_banque_postale", LBP)
        self.assertEqual([(i["savings_kind"], i["balance"]) for i in out], [("autre", Decimal("300")), ("lep", Decimal("7000"))])

    def test_liste_nue_fortuneo(self):
        out, ignored = wb.to_imports("fortuneo", FORTUNEO)
        self.assertEqual([(i["external_id"], i["type"]) for i in out], [("site:fortuneo:f1", "pea")])

    def test_registre_coherent(self):
        for key, b in wb.BANKS.items():
            self.assertIn(b["flow"], ("keypad", "password"), key)
            self.assertEqual({f["name"] for f in b["fields"]}, set(b["params"]), key)
            self.assertTrue(b["url"].startswith("http://"), key)
        self.assertEqual(len({b["institution"] for b in wb.BANKS.values()}), len(wb.BANKS))   # une institution par entrée

    def test_corps_initiation(self):
        self.assertEqual(wb.initiate_body("caisse_epargne", {"login": "12345"}), {"customerId": "12345"})
        self.assertEqual(wb.initiate_body("bnp", {"login": "1234567"}), {"customerId": "1234567", "brand": "bnp"})
        self.assertEqual(wb.initiate_body("hellobank", {"login": "1234567"})["brand"], "hellobank")
        self.assertEqual(wb.initiate_body("banque_populaire", {"login": "x1", "region": "BRED"}), {"customerId": "x1", "region": "BRED"})
        self.assertEqual(wb.initiate_body("fortuneo", {"login": "u", "password": " p "}), {"login": "u", "password": " p "})
        self.assertEqual(wb.initiate_body("boursobank", {"login": "u", "password": "p"}), {"customerId": "u", "password": "p"})

    def test_corps_initiation_refuse_les_saisies_invalides(self):
        for bank, vals in [("caisse_epargne", {"login": "12a"}), ("caisse_epargne", {}), ("banque_populaire", {"login": "x", "region": "ZZ"}),
                           ("fortuneo", {"login": "u"}), ("boursobank", {"login": "u" * 200, "password": "p"})]:
            with self.assertRaises(wb.WebBankError, msg=f"{bank} {vals}"):
                wb.initiate_body(bank, vals)


class SessionTest(unittest.TestCase):
    def test_session_chiffree_aller_retour(self):
        os.environ["BANK_WEB_KEY"] = Fernet.generate_key().decode()
        sealed = wb.seal('{"cookies": []}')
        self.assertNotIn("cookies", sealed)
        self.assertEqual(wb.unseal(sealed), '{"cookies": []}')

    def test_cle_changee_demande_une_reconnexion(self):
        os.environ["BANK_WEB_KEY"] = Fernet.generate_key().decode()
        sealed = wb.seal("x")
        os.environ["BANK_WEB_KEY"] = Fernet.generate_key().decode()
        with self.assertRaises(wb.WebBankError) as e:
            wb.unseal(sealed)
        self.assertTrue(e.exception.expired)

    def test_sans_cle_desactive(self):
        os.environ.pop("BANK_WEB_KEY", None)
        with self.assertRaises(wb.WebBankError) as e:
            wb.seal("x")
        self.assertEqual(e.exception.status, 503)


class ResumeTest(unittest.TestCase):
    def test_resume(self):
        self.assertEqual(wb.summary({"accounts": [1, 2], "linked": 1, "ignored": 2}),
                         "2 comptes à jour · 1 saisi à la main repris · 2 contrats non pris en charge (PEA, assurances…).")
        self.assertEqual(wb.summary({"accounts": [1], "linked": 0, "ignored": 0}), "1 compte à jour.")


if __name__ == "__main__":
    unittest.main()
