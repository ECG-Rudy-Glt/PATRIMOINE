"""Évolution d'un compte : écart brut, versements et gain d'un placement (sans base).
Lancer depuis services/ledger : DATABASE_URL=postgresql://... python -m unittest discover tests"""
import unittest
from app import main


class EvolutionTest(unittest.TestCase):
    def test_pea_avec_versements(self):       # 10 000 € -> 13 000 € dont 2 000 € versés : 1 000 € de gain
        r = main.evolution_split(10000, 13000, 2000, True)
        self.assertEqual((r["delta"], r["pct"], r["contributions"], r["gain"]), (3000, 30.0, 2000, 1000))

    def test_retrait_compte_en_negatif(self):  # 500 € retirés : le gain est l'écart + 500
        r = main.evolution_split(5000, 4700, -500, True)
        self.assertEqual((r["contributions"], r["gain"]), (-500, 200))

    def test_placement_sans_operations_connues(self):
        r = main.evolution_split(8000, 8400, None, True)
        self.assertEqual((r["delta"], r["contributions"], r["gain"]), (400, None, None))

    def test_livret_pas_de_gain_affiche(self):  # un livret : seulement l'évolution brute
        r = main.evolution_split(1000, 1100, 90, False)
        self.assertEqual((r["delta"], r["gain"]), (100, None))

    def test_depart_nul(self):
        self.assertIsNone(main.evolution_split(0, 100, None, False)["pct"])


if __name__ == "__main__":
    unittest.main()
