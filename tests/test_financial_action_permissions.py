import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import security_adapter as security

class FinancialActionPermissionTests(unittest.TestCase):
    def test_transfers_and_refunds_are_finance_journal_actions(self):
        self.assertIn('journals', security.MODULES)
        self.assertIn('create', security.RULES['FINANCE']['journals'])
        self.assertNotIn('create', security.RULES['REVENUE'].get('journals', set()))
        self.assertNotIn('create', security.RULES['EXPENSES'].get('journals', set()))

    def test_ui_routes_transfer_and_refund_to_journals(self):
        app = (Path(__file__).resolve().parents[1] / 'src' / 'app.py').read_text(encoding='utf-8')
        self.assertIn('"التحويلات":"journals"', app)
        self.assertIn('"المردودات":"journals"', app)
        self.assertIn('"add_transfer":"journals"', app)
        self.assertIn('"add_refund":"journals"', app)

if __name__ == '__main__':
    unittest.main()
