import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


class Stage341MonthClosePaidCashSummaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'stage341.sqlite'
        db.initialize(self.path)
        from security_adapter import create_first_admin
        with db.get_connection(self.path) as c:
            create_first_admin(c, 'stage341_admin', 'مدير اختبار', 'Stage341#SecurePass')
            self.user = c.execute("SELECT user_id FROM users WHERE username='stage341_admin'").fetchone()[0]
            self.captain = c.execute("INSERT INTO captains(captain_name) VALUES('كابتن ملخص الصرف')").lastrowid

    def tearDown(self):
        self.tmp.cleanup()

    def test_month_close_counts_actual_cash_payment_by_payment_date_only(self):
        db.add_captain_payment({
            'payment_date': '2026-07-05', 'captain_id': self.captain,
            'wage_type': 'ROWING_MONTHLY', 'amount': 9560,
            'payment_account_code': '101', 'notes': 'أجر شهري مدفوع بالكامل'
        }, self.user, self.path)

        july = db.get_month_close_readiness('2026-07', self.path, as_of='2026-12-02')
        june = db.get_month_close_readiness('2026-06', self.path, as_of='2026-12-02')

        self.assertTrue(july['ready'])
        self.assertEqual(july['paid_total'], 9560)
        self.assertEqual(july['paid_count'], 1)
        self.assertEqual(july['paid_by_captain'][0]['captain_id'], self.captain)
        self.assertEqual(july['paid_by_captain'][0]['paid_amount'], 9560)
        self.assertEqual(july['accrued_total'], 0)
        self.assertEqual(july['remaining_total'], 0)
        self.assertEqual(june['paid_total'], 0)
        self.assertEqual(june['paid_by_captain'], [])



if __name__ == '__main__':
    unittest.main()
