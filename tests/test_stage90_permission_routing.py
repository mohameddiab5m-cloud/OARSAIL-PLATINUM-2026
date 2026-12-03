import pathlib
import re
import unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]
class Stage90PermissionRoutingTests(unittest.TestCase):
    def test_new_financial_actions_are_registered(self):
        source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        for entry in ('"add_staff_advance":"advances"', '"repay_staff_advance":"advances"', '"add_gratuity":"expenses"', '"add_customer_commission":"expenses"'):
            self.assertIn(entry, source)
if __name__ == "__main__": unittest.main()
