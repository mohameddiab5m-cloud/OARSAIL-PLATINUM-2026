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

class Stage245CaptainRateDateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'stage245.sqlite'
        db.initialize(self.path)
        from security_adapter import create_first_admin
        with db.get_connection(self.path) as c:
            create_first_admin(c, 'stage245_admin', 'مدير اختبار', 'Stage245#SecurePass')
            self.user = c.execute("SELECT user_id FROM users WHERE username='stage245_admin'").fetchone()[0]
            activity = c.execute("SELECT activity_id,revenue_account_code FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()
            self.captain = c.execute("INSERT INTO captains(captain_name) VALUES('كابتن اختبار 245')").lastrowid
        self.activity = activity

    def tearDown(self):
        self.tmp.cleanup()

    def test_bulk_shift_changes_only_rate_and_wage_journal_dates(self):
        rid = db.add_revenue({
            'revenue_date':'2026-11-01', 'activity_id':self.activity['activity_id'],
            'description':'عملية اختبار', 'customer_name':'عميل اختبار', 'total_amount':500,
            'cash_amount':500, 'bank_amount':0, 'vodafone_amount':0, 'waffarha_amount':0,
            'revenue_account_code':self.activity['revenue_account_code']
        }, self.user, self.path)
        db.record_kayak_captain_rates(rid, 'Yacht Drive', 2, [self.captain], self.user, self.path, rate_value=75)
        with db.get_connection(self.path) as c:
            before = c.execute("SELECT r.revenue_date,k.rate_date,k.wage_journal_id FROM revenues r JOIN kayak_operation_captains k USING(revenue_id) WHERE r.revenue_id=?",(rid,)).fetchone()
        result = db.shift_kayak_captain_rate_day('2026-11-01','2026-10-31',self.user,self.path)
        self.assertEqual(result['assignments'],1)
        with db.get_connection(self.path) as c:
            after = c.execute("SELECT r.revenue_date,k.rate_date,k.wage_journal_id FROM revenues r JOIN kayak_operation_captains k USING(revenue_id) WHERE r.revenue_id=?",(rid,)).fetchone()
        self.assertEqual(after['revenue_date'],'2026-11-01')
        self.assertEqual(after['rate_date'],'2026-10-31')
        self.assertIsNone(before['wage_journal_id'])
        self.assertIsNone(after['wage_journal_id'])
        summary = db.captain_wage_period_summary('2026-10-31','2026-10-31',self.path)
        self.assertEqual(summary['kayak'][0]['accrued_amount'],75)
        self.assertEqual(db.captain_wage_period_summary('2026-11-01','2026-11-01',self.path)['kayak'],[])

if __name__ == '__main__':
    unittest.main()
