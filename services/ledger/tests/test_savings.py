"""Épargne détectée d'après les virements (données fictives)."""
import unittest
from datetime import date
from decimal import Decimal

from app.savings import account_story, attribute, bank_reading, by_cycle, detect, display_names, earnings, kind_of, past_correction, usual_deposits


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


def d(day, month=11):
    return date(2026, month, day)


LIVRET = {"id": 1, "type": "livret", "savings_kind": "livret_a", "balance": 900.0}
PEA = {"id": 2, "type": "pea", "savings_kind": None, "balance": 520.0}
AV = {"id": 3, "type": "assurance_vie", "savings_kind": None, "balance": 1000.0}


def own(amount, day, label="Versement", paired=True, internal=False, account_id=1):
    return {"account_id": account_id, "booked_on": d(day), "amount": amount, "label": label, "paired": paired, "internal": internal}


def day_mv(label, amount, day=5):
    return {"label": label, "amount": amount, "booked_on": d(day)}


class ProgressTest(unittest.TestCase):
    def test_destination_par_le_libelle_puis_deduite(self):
        mv = attribute([LIVRET, PEA, AV], [own(100.0, 5)], [day_mv("VIR ASSUREUR VIE", -300.0), day_mv("VIR DURAND ALEX", -500.0, 6)])
        self.assertEqual([(m["account_id"], m["amount"], m["inferred"]) for m in mv], [(1, 100.0, False), (3, 300.0, False), (2, 500.0, True)])

    def test_rien_de_deduit_si_ambigu_ou_incoherent(self):
        for accounts, amount in (([PEA, AV], -500.0), ([PEA], -5000.0), ([LIVRET], -10.0)):   # deux candidats ; trop d'argent ; aucun candidat
            ops = [own(1.0, 1)] if accounts == [LIVRET] else []
            mv = [m for m in attribute(accounts, ops, [day_mv("VIR DURAND ALEX", amount)]) if m["code"]]
            self.assertEqual([m["account_id"] for m in mv], [None], accounts)

    def test_virement_non_apparie_pas_compte_deux_fois(self):
        mv = attribute([LIVRET], [own(100.0, 12, paired=False)], [day_mv("VIR vers LIVRET A", -100.0, 5)])
        self.assertEqual(len(mv), 1)

    def test_deux_livrets_de_meme_nature(self):
        mv = attribute([LIVRET], [own(50.0, 2)], [day_mv("VIR vers LIVRET A", -70.0)])    # celui d'un autre établissement, non suivi
        self.assertEqual([(m["account_id"], m["amount"]) for m in mv], [(1, 50.0), (None, 70.0)])

    def test_par_cycle_sans_interets_ni_virement_entre_livrets(self):
        mv = attribute([LIVRET], [own(100.0, 5), own(-30.0, 8), own(12.0, 9, "INTERETS 2026", paired=False), own(40.0, 10, internal=True)], [])
        out = by_cycle(mv, [{"cycle": d(1), "starts": d(1), "ends": d(30), "complete": True},
                            {"cycle": d(1, 12), "starts": d(1, 12), "ends": d(31, 12), "complete": False}], {1: "Livret A"})
        self.assertEqual([(m["deposits"], m["withdrawals"], m["net"], m["total"]) for m in out], [(100.0, 30.0, 70.0, 70.0), (0, 0, 0, 70.0)])
        self.assertEqual(out[0]["by"], {"Livret A": 70.0})

    def test_versement_habituel_sans_les_virements_ponctuels(self):
        cycles = [{"starts": d(1, m), "ends": d(28, m), "complete": m < 12} for m in (10, 11, 12)]
        at = lambda amount, month, account=3, **k: {"account_id": account, "amount": amount, "day": d(5, month), "interest": False, "transfer": False, **k}
        mv = [at(5000.0, 10), at(300.0, 11), at(900.0, 12), at(-50.0, 10, 1), at(80.0, 11, 1), at(40.0, 10, 2), at(40.0, 11, 2, interest=True)]
        self.assertEqual(usual_deposits(mv, cycles), {3: 300.0, 1: 0, 2: 0})
        self.assertEqual(usual_deposits(mv, cycles[2:]), {})


class StoryTest(unittest.TestCase):
    def val(self, day, balance, estimated=False):
        return {"day": d(day), "balance": balance, "estimated": estimated}

    def test_livret_soldes_recalcules(self):
        mv = attribute([LIVRET], [own(100.0, 5), own(5.0, 6, "INTERETS", paired=False)], [])
        s = account_story(LIVRET, mv, [self.val(4, 795.0, True), self.val(5, 895.0, True), self.val(6, 900.0)])
        self.assertEqual((s["net"], s["interest"], s["opened"], s["curve"][0]["paid"], s["curve"][-1]["paid"]), (100.0, 5.0, False, 795.0, 895.0))

    def test_placement_ouvert_pendant_la_periode(self):      # 500 versés, vaut 520 : histoire reconstituée, aucun gain déduit
        mv = attribute([PEA], [], [day_mv("VIR vers PEA", -300.0, 3), day_mv("VIR vers PEA", -200.0, 10)])
        s = account_story(PEA, mv, [self.val(20, 520.0)])
        self.assertEqual((s["opened"], s["bank"], s["interest"], s["reconstructed"]), (True, None, None, True))
        self.assertEqual([(p["paid"], p["value"]) for p in s["curve"]], [(300.0, None), (500.0, None), (500.0, 520.0)])

    def test_placement_plus_ancien(self):   # 100 versés avant, 50 après ; le passé reste inconnu
        mv = attribute([AV], [], [day_mv("VIR ASSUREUR VIE", -100.0, 3), day_mv("VIR ASSUREUR VIE", -50.0, 15)])
        s = account_story(AV, mv, [self.val(10, 900.0), self.val(20, 1000.0)])
        self.assertEqual((s["opened"], s["opening"], s["reconstructed"]), (False, 800.0, True))

    def test_patrimoine_passe_ne_baisse_pas_quand_on_verse(self):   # avant : 0, puis 300, puis 500 versés ; premier solde 520 le 20
        mv = attribute([PEA], [], [day_mv("VIR vers PEA", -300.0, 3), day_mv("VIR vers PEA", -200.0, 10)])
        s = account_story(PEA, mv, [self.val(20, 520.0)])
        self.assertEqual([520 + past_correction(s, d(x), d(20), 520.0) for x in (1, 3, 9, 10, 20, 25)], [0, 300, 300, 500, 520, 520])

    def test_noms_distincts(self):
        self.assertEqual(display_names([{"id": 1, "type": "livret", "name": "Livret A"}, {"id": 2, "type": "livret", "name": "Livret A"},
                                        {"id": 3, "type": "assurance_vie", "name": "Contrat 1"}]),
                         {1: "Livret A", 2: "Livret A n°2", 3: "Assurance-vie · Contrat 1"})

    def test_compte_sans_aucun_mouvement(self):
        s = account_story(AV, [], [self.val(10, 1000.0)])
        self.assertEqual((s["net"], s["interest"], s["bank"], s["opened"]), (0, None, None, False))

    def test_plus_value_de_la_banque_recopiee(self):      # la banque affiche 12,34 : c'est ce chiffre, pas 520 - 500
        line = {"label": "Fonds A", "isin": None, "quantity": "3", "value": "515", "gain": "12.34"}
        mv = attribute([PEA], [], [day_mv("VIR vers PEA", -500.0, 3)])
        s = account_story(PEA, mv, [self.val(20, 520.0)], {"day": d(20), "cash": "5", "lines": [line]})
        self.assertEqual((s["bank"]["gain"], s["bank"]["cash"], s["bank"]["lines"][0]["gain"]), (12.34, 5.0, 12.34))
        autre = account_story(AV, [], [self.val(20, 1000.0)])
        livret = account_story(LIVRET, attribute([LIVRET], [own(100.0, 5)], []), [self.val(6, 900.0)])
        stories = [{**s, "type": "pea"}, {**autre, "type": "assurance_vie"}, {**livret, "type": "livret"}]
        self.assertEqual(earnings(stories), {"gain": 12.34, "gain_accounts": 1, "invested_accounts": 2, "interest": 0})

    def test_pas_de_total_si_une_ligne_est_sans_plus_value(self):
        r = lambda *g: bank_reading({"day": d(20), "cash": None, "lines": [{"value": "1", "gain": x} for x in g]})["gain"]
        self.assertEqual((r("5", "-7.5"), r("5", None), r()), (-2.5, None, None))
        self.assertIsNone(bank_reading(None))


if __name__ == "__main__":
    unittest.main()
