"""Épargne détectée d'après les virements (données fictives)."""
import unittest
from datetime import date
from decimal import Decimal

from app.savings import detect, kind_of


def mv(label, amount, day=5):
    return {"label": label, "amount": Decimal(amount), "booked_on": date(2026, 11, day)}


MOVES = [mv("VIR Virement depuis LIVRET A DURAND", "80", 20), mv("VIR vers Livret A", "-100"), mv("VIR SEPA ASSUREUR VIE", "-300"),
         mv("VIR vers PEA", "-50"), mv("VIR Virement DURAND ALEX", "-500")]


class SavingsTest(unittest.TestCase):
    def test_natures(self):
        for label, code in (("VIR LIVRET AVENIR", "autre_livret"), ("VIR LDD", "ldds"), ("PRLV LINXEA", "assurance_vie"),
                            ("VIR livret jeune", "livret_jeune"), (None, "inconnu")):
            self.assertEqual(kind_of(label)[0], code, label)

    def test_rien_de_suivi(self):
        out = {g["code"]: g for g in detect(MOVES, [])}
        self.assertEqual(set(out), {"livret_a", "assurance_vie", "pea", "inconnu"})
        self.assertEqual((out["livret_a"]["deposits"], out["livret_a"]["withdrawals"]), (100, 80))
        self.assertEqual((out["livret_a"]["first"], out["livret_a"]["last"]), (date(2026, 11, 5), date(2026, 11, 20)))

    def test_comptes_deja_suivis_non_proposes(self):
        out = detect(MOVES, [{"type": "livret", "savings_kind": "livret_a"}, {"type": "pea", "savings_kind": None}])
        self.assertEqual([g["code"] for g in out], ["assurance_vie"])


if __name__ == "__main__":
    unittest.main()
