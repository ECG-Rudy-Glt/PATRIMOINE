"""Échéance de la synchro automatique, sans réseau ni base."""
import os
import unittest
from datetime import datetime, timedelta, timezone

os.environ.setdefault("EB_APP_ID", "test")
from app import schedule  # noqa: E402

NOW = datetime(2026, 11, 5, 12, tzinfo=timezone.utc)
H = timedelta(hours=1)


class DueTest(unittest.TestCase):
    def test_echeance(self):
        self.assertTrue(schedule.due(None, None, 12 * H, NOW))
        self.assertTrue(schedule.due(NOW - 12 * H, None, 12 * H, NOW))
        self.assertFalse(schedule.due(NOW - 11 * H, None, 12 * H, NOW))

    def test_echec_recent_pas_reessaye_tout_de_suite(self):
        self.assertFalse(schedule.due(NOW - 48 * H, NOW - H, 12 * H, NOW))

    def test_intervalle(self):
        for value, expected in (("", None), ("0", None), ("abc", None), ("12", 12 * H), ("1", 6 * H)):
            os.environ["BANK_SYNC_HOURS"] = value
            self.assertEqual(schedule.interval(), expected, value)
        os.environ.pop("BANK_SYNC_HOURS")


if __name__ == "__main__":
    unittest.main()
