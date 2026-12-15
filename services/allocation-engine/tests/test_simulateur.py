"""Simulateur d'épargne (données fictives)."""
import os
import unittest

os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost/test")
from app import simulator as sm  # noqa: E402


def acc(key, type_="livret", balance=0.0, monthly=0.0, rate=0.0, ceiling=None, share=0, usual=0.0, added=False):
    return {"key": key, "type": type_, "balance": balance, "monthly": monthly, "rate": rate, "ceiling": ceiling, "share": share, "usual": usual, "added": added}


class ReglagesTest(unittest.TestCase):
    def test_part_en_bourse_d_apres_le_releve(self):
        r = {"cash": "750", "lines": [{"value": "250"}, {"value": None}]}
        self.assertEqual((sm.market_share("assurance_vie", r), sm.market_share("pea", None), sm.market_share("livret", r)), (25, 100, 0))
        self.assertEqual(sm.market_share("cto", {"cash": None, "lines": []}), 100)

    def test_taux_de_depart(self):
        f = lambda t, k=None, own=None, share=0: sm.default_rate(t, k, own, {"livret_a": 2.0}, 5.0, share)
        self.assertEqual(f("livret", "livret_a"), (2.0, "officiel"))
        self.assertEqual(f("livret", "livret_jeune"), (2.0, "officiel"))
        self.assertEqual(f("livret", "pel", 1.2), (1.2, "compte"))
        self.assertEqual(f("livret", "autre"), (0.0, "a_saisir"))               # taux inconnu : demandé, pas inventé
        self.assertEqual(f("assurance_vie", share=25), (2.75, "hypothese"))
        self.assertEqual((f("courant")[1], f("immobilier")[1], f("autre")[1]), ("compte", "a_saisir", "a_saisir"))


class MoteurTest(unittest.TestCase):
    def test_interets_composes(self):
        self.assertAlmostEqual(sm.grow(1000, 0, 5, 120)[0][-1], 1000 * 1.05 ** 10, places=4)

    def test_plafond_bloque_les_versements_pas_les_interets(self):
        v, over, full = sm.grow(900, 60, 0, 12, ceiling=1000)
        self.assertEqual((v[-1], over[-1], full), (1000, 620, 2))
        self.assertGreater(sm.grow(1000, 10, 3, 12, ceiling=1000)[0][-1], 1000)

    def test_decouvert(self):
        self.assertEqual(sm.grow(-100, 0, 5, 12, share=100, crash_pct=50, crash_month=6)[0][-1], -100)

    def test_chute_sur_la_seule_part_en_bourse(self):
        r = sm.simulate([acc("l", balance=1000), acc("p", "pea", 1000, share=100), acc("v", "assurance_vie", 1000, share=50)], 2, [], 40, 1)
        self.assertEqual(r["points"][-1]["values"], {"l": 1000, "p": 600, "v": 800})
        self.assertEqual(r["points"][0]["values"]["p"], 1000)

    def test_transfert_limite_au_solde_et_au_plafond(self):
        a = [acc("c", "courant", 500), acc("l", balance=900, ceiling=1000), acc("n", "pea", added=True)]
        self.assertEqual(sm.apply_moves(a, [{"source": "c", "target": "l", "amount": 300}]), ({"c": 400, "l": 1000, "n": 0}, 100))
        self.assertEqual(sm.apply_moves(a, [{"source": "c", "target": "n", "amount": 9999}])[1], 500)
        self.assertEqual(sm.apply_moves(a, [{"source": "c", "target": "c", "amount": 5}, {"source": "x", "target": "c", "amount": 5}])[1], 0)

    def test_comparaison_avec_les_habitudes(self):
        r = sm.simulate([acc("l", balance=100, monthly=50, usual=20), acc("n", "pea", monthly=10, share=100, added=True)], 1, [])
        self.assertEqual((r["start"], r["paid"], r["final"], r["usual_final"], r["usual_paid"], r["growth"], r["monthly"]), (100, 720, 820, 340, 240, 0, 60))

    def test_rien_ne_se_perd_quand_un_livret_est_plein(self):
        r = sm.simulate([acc("l", balance=990, monthly=10, ceiling=1000)], 1, [])
        self.assertEqual((r["final"], r["points"][-1]["unplaced"], r["accounts"]["l"]["full_month"]), (1110, 110, 2))

    def test_ou_mettre_100_euros_de_plus(self):
        a = [acc("l", rate=2), acc("p", "pea", rate=5, share=100), acc("plein", balance=1000, rate=3, ceiling=1000), acc("c", "courant")]
        self.assertEqual([x["key"] for x in sm.simulate(a, 10, [])["compare"]], ["p", "l", "plein"])
        r = sm.simulate(a, 10, [], 50, 10)["compare"]                           # chute à la fin : le livret passe devant
        self.assertEqual((r[0]["key"], r[-1]["key"]), ("l", "p"))
        self.assertLess(r[-1]["gain"], 0)

    def test_objectif_et_reserve(self):
        a = [acc("l", balance=100, monthly=100, usual=50), acc("p", "pea", share=100)]
        r = sm.simulate(a, 1, [{"source": "l", "target": "p", "amount": 60}], target=600, reserve=90)
        self.assertEqual((r["reached"], r["usual_reached"], r["reserve_gap"], r["moved"]), (5, 10, 50, 60))
        self.assertIsNone(sm.simulate(a, 1, [], target=1e6)["reached"])

    def test_aucun_compte(self):
        r = sm.simulate([], 5, [])
        self.assertEqual((r["final"], r["compare"], len(r["points"])), (0, [], 6))


if __name__ == "__main__":
    unittest.main()
