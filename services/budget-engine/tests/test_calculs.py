"""Fonctions pures du moteur budgétaire (sans base). Lancer depuis services/budget-engine : python -m unittest discover tests"""
import os
import unittest
from datetime import date
from decimal import Decimal

os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost/test")
from app import main as be  # noqa: E402


def mv(i, acc, jour, montant, kind="internal"):
    return {"id": i, "account_id": acc, "booked_on": date(2026, 10, jour), "amount": Decimal(montant), "kind": kind}


class MarchandTest(unittest.TestCase):
    def test_libelles_carte(self):
        self.assertEqual(be.merchant_key("CB AMAZON PAYMENTS FACT 150926 874076******9"), "AMAZON PAYMENTS")
        self.assertEqual(be.merchant_key("PRLV SEPA SPOTIFY 12345678"), "SPOTIFY")
        self.assertEqual(be.merchant_key("CARTE 04/10/26 LIDL 3645 CB*1111"), "LIDL")

    def test_contrepartie(self):
        self.assertEqual(be.counterpart("VIR INST MARTIN ALEX N2"), "MARTIN ALEX N2")
        self.assertEqual(be.counterpart(None), "COMPTE NON SUIVI")


class AppariementTest(unittest.TestCase):
    def test_debit_et_credit_apparies(self):
        pairs = be.pair_transfers([mv(1, 1, 1, "-100"), mv(2, 2, 2, "100")])
        self.assertEqual(len(pairs), 1)
        self.assertEqual((pairs[0]["out"]["id"], pairs[0]["in"]["id"]), (1, 2))

    def test_paires_de_la_base_prioritaires(self):
        # la base a apparié 1 et 3 ; la règle aurait choisi 2, plus proche
        a, b, c = mv(1, 1, 1, "-100", "savings"), mv(2, 2, 1, "100"), mv(3, 3, 3, "100")
        a["pair_id"], c["pair_id"] = 3, 1
        self.assertEqual([(p["out"]["id"], p["in"]["id"]) for p in be.pair_transfers([a, b, c])], [(1, 3)])

    def test_montants_differents_ou_trop_eloignes(self):
        self.assertEqual(be.pair_transfers([mv(1, 1, 1, "-100"), mv(2, 2, 2, "99")]), [])
        self.assertEqual(be.pair_transfers([mv(1, 1, 1, "-100"), mv(2, 2, 9, "100")]), [])

    def test_meme_compte_jamais_apparie_et_credit_utilise_une_fois(self):
        self.assertEqual(be.pair_transfers([mv(1, 1, 1, "-100"), mv(2, 1, 1, "100")]), [])
        p = be.pair_transfers([mv(1, 1, 1, "-50"), mv(2, 1, 2, "-50"), mv(3, 2, 2, "50")])
        self.assertEqual(len(p), 1)


class CyclesTest(unittest.TestCase):
    def test_cycle_supprime_solde_net_conserve(self):
        links = {(1, 2): Decimal(10), (2, 1): Decimal(4)}
        be.cancel_cycles(links, {1, 2})
        self.assertEqual(links, {(1, 2): Decimal(6)})

    def test_pas_de_cycle_inchange(self):
        links = {(1, 2): Decimal(5), (2, 3): Decimal(5)}
        be.cancel_cycles(links, {1, 2, 3})
        self.assertEqual(len(links), 2)


class FiscalTest(unittest.TestCase):
    RULES = {"lep.rfr.base": {"value": Decimal("23028")}, "lep.rfr.demi_part": {"value": Decimal("6149")}}

    def test_plafond_lep_par_parts(self):
        self.assertEqual(be.lep_ceiling(self.RULES, Decimal("1")), 23028)
        self.assertEqual(be.lep_ceiling(self.RULES, Decimal("1.5")), 29177)
        self.assertEqual(be.lep_ceiling(self.RULES, Decimal("2")), 35326)

    def test_nature_du_livret_d_apres_le_nom(self):
        for nom, kind in (("LEP Sam", "lep"), ("LDDS Sam", "ldds"), ("Livret bleu Sam", "livret_a"), ("Livret A Alex", "livret_a"),
                          ("Livret jeune Alex", "livret_jeune"), ("Livret Ecureuil", None), ("Épargne populaire", "lep")):
            self.assertEqual(be.infer_savings_kind(nom), kind, nom)


class ContratsEvitablesTest(unittest.TestCase):
    def test_chaque_categorie_evitable_existe_une_fois(self):
        codes = [c for _, _, cats in be.AVOID_GROUPS for c in cats]
        self.assertEqual(len(codes), len(set(codes)))
        self.assertIn("telecom", codes)


class QuinzaineTest(unittest.TestCase):
    """Intérêts des livrets, règle de la quinzaine."""
    D = Decimal

    def test_24_quinzaines(self):
        q = be.quinzaines(2026)
        self.assertEqual(len(q), 24)
        self.assertEqual(q[3], (date(2026, 2, 16), date(2026, 2, 28)))
        self.assertEqual(q[-1], (date(2026, 12, 16), date(2026, 12, 31)))

    def test_solde_constant_taux_fixe(self):
        r = be.quinzaine_interest([(date(2025, 12, 31), self.D("10000"))], 2026, lambda d: self.D("1.5"), date(2027, 1, 1))
        self.assertEqual(r["gross"], self.D("150.00"))
        self.assertEqual(r["earned"], self.D("150.00"))
        self.assertFalse(r["backfilled"])
        self.assertFalse(r["projected"])

    def test_versement_compte_a_la_quinzaine_suivante(self):
        # 0 € puis 2 400 € versés le 10/01 : rien sur la 1re quinzaine, 23 quinzaines à 2 400 € x 1,2 % / 24
        pts = [(date(2025, 12, 31), self.D("0")), (date(2026, 1, 10), self.D("2400"))]
        r = be.quinzaine_interest(pts, 2026, lambda d: self.D("1.2"), date(2027, 1, 1))
        self.assertEqual(r["gross"], self.D("27.60"))

    def test_retrait_compte_des_le_debut_de_sa_quinzaine(self):
        # 2 400 € puis retrait à 0 le 20/12 : la 2e quinzaine de décembre ne rapporte plus rien
        pts = [(date(2025, 12, 31), self.D("2400")), (date(2026, 12, 20), self.D("0"))]
        r = be.quinzaine_interest(pts, 2026, lambda d: self.D("1.2"), date(2027, 1, 1))
        self.assertEqual(r["gross"], self.D("27.60"))

    def test_changement_de_taux_au_1er_aout(self):
        rate_on = be.rate_lookup([
            {"kind": "livret_a", "valid_from": date(2026, 2, 1), "rate": self.D("1.5")},
            {"kind": "livret_a", "valid_from": date(2025, 8, 1), "rate": self.D("1.7")},
            {"kind": "livret_a", "valid_from": date(2026, 8, 1), "rate": self.D("1.7")},
        ])
        self.assertEqual(rate_on("livret_a", date(2026, 1, 16)), self.D("1.7"))
        self.assertEqual(rate_on("livret_a", date(2026, 7, 16)), self.D("1.5"))
        self.assertIsNone(rate_on("lep", date(2026, 1, 1)))
        # 12 000 € toute l'année : 2 quinzaines à 1,7 %, 12 à 1,5 %, 10 à 1,7 % → 12 000 x (2x1,7 + 12x1,5 + 10x1,7) / 2 400
        r = be.quinzaine_interest([(date(2025, 12, 1), self.D("12000"))], 2026,
                                  lambda d: rate_on("livret_a", d), date(2027, 1, 1))
        self.assertEqual(r["gross"], self.D("192.00"))

    def test_part_acquise_et_estimation(self):
        r = be.quinzaine_interest([(date(2026, 10, 5), self.D("2400"))], 2026, lambda d: self.D("1.2"), date(2026, 7, 1))
        self.assertEqual(r["earned"], self.D("14.40"))   # 12 quinzaines terminées au 1er juillet
        self.assertTrue(r["backfilled"])
        self.assertTrue(r["projected"])
        self.assertIsNone(be.quinzaine_interest([], 2026, lambda d: self.D("1"), date(2026, 7, 1)))

    def test_solde_negatif_ne_rapporte_rien(self):
        r = be.quinzaine_interest([(date(2025, 1, 1), self.D("-50"))], 2026, lambda d: self.D("3"), date(2027, 1, 1))
        self.assertEqual(r["gross"], self.D("0.00"))

    def test_natures_livret_jeune_pel_cel(self):
        self.assertEqual(be.infer_savings_kind("Livret jeune Alex"), "livret_jeune")
        self.assertEqual(be.infer_savings_kind("PEL Sam"), "pel")
        self.assertEqual(be.infer_savings_kind("Compte épargne logement"), "cel")
        self.assertEqual(be.infer_savings_kind("Livret bleu Sam"), "livret_a")


if __name__ == "__main__":
    unittest.main()
