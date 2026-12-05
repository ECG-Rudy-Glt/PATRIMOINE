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
            {"externalId": "1", "kind": "PEA", "balance": "1", "currency": "EUR"},
            {"externalId": "2", "kind": "LIVRET_A", "balance": "1", "currency": "USD"}], "unsupported": []})
        self.assertEqual((out, ignored), ([], 2))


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
