import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from core.budget import BudgetExceeded, Ledger, estimate_video


class BudgetTests(unittest.TestCase):
    def test_estimate(self):
        once, worst = estimate_video([{"seconds": 5}, {"seconds": 1.2}], "720P")
        self.assertEqual((once, worst), (Decimal("0.70"), Decimal("2.10")))

    def test_cap_survives_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.json"
            Ledger(path, Decimal("1")).charge("a", Decimal("0.60"))
            again = Ledger(path, Decimal("1"))
            again.charge("b", Decimal("0.40"))
            with self.assertRaises(BudgetExceeded):
                again.charge("c", Decimal("0.01"))
            self.assertEqual(again.spent, Decimal("1.00"))
