import os, tempfile, unittest, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage153HistoricalTransactionIntakeTests(unittest.TestCase):
    def setUp(self):
        fd,self.path=tempfile.mkstemp(suffix='.sqlite'); os.close(fd)
        db.initialize(self.path)
    def tearDown(self):
        if os.path.exists(self.path): os.remove(self.path)

    def test_revenue_expense_and_subscription_accept_prior_year_dates(self):
        with db.get_connection(self.path) as c:
            activity=c.execute("SELECT activity_id,revenue_account_code FROM activities WHERE activity_name='KAYAKING'").fetchone()
            plan=c.execute('SELECT plan_id FROM subscription_plans WHERE is_active=1 ORDER BY plan_id LIMIT 1').fetchone()
        rid=db.add_revenue({'revenue_date':'2024-03-15','activity_id':activity['activity_id'],
            'description':'إيراد تاريخي','total_amount':300,'cash_amount':300,
            'revenue_account_code':activity['revenue_account_code']},None,self.path)
        eid=db.add_expense({'expense_date':'2024-03-16','description':'مصروف تاريخي','amount':50,
            'cash_amount':50,'expense_account_code':'6200'},None,self.path)
        sid=db.add_subscription({'sale_date':'2024-03-17','plan_id':plan['plan_id'],
            'customer_name':'مشترك تاريخي','amount':200,'payment_method':'Cash'},None,self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT revenue_date FROM revenues WHERE revenue_id=?',(rid,)).fetchone()[0],'2024-03-15')
            self.assertEqual(c.execute('SELECT expense_date FROM expenses WHERE expense_id=?',(eid,)).fetchone()[0],'2024-03-16')
            self.assertEqual(c.execute('SELECT sale_date FROM subscription_sales WHERE sale_id=?',(sid,)).fetchone()[0],'2024-03-17')
            rows=c.execute("SELECT journal_date,COUNT(*) n FROM journal_entries GROUP BY journal_date ORDER BY journal_date").fetchall()
            self.assertEqual([r['journal_date'] for r in rows],['2024-03-15','2024-03-16','2024-03-17'])
            unbalanced=c.execute('''SELECT j.journal_id FROM journal_entries j JOIN journal_lines l USING(journal_id)
                GROUP BY j.journal_id HAVING ABS(SUM(l.debit)-SUM(l.credit))>0.009''').fetchall()
            self.assertEqual(unbalanced,[])

    def test_closed_historical_period_still_blocks_posting(self):
        db.close_accounting_period('2024-03-01','2024-03-31',None,'إقفال فترة تاريخية',self.path)
        with db.get_connection(self.path) as c:
            activity=c.execute("SELECT activity_id,revenue_account_code FROM activities WHERE activity_name='KAYAKING'").fetchone()
        with self.assertRaisesRegex(ValueError,'مغلقة'):
            db.add_revenue({'revenue_date':'2024-03-15','activity_id':activity['activity_id'],
                'description':'محاولة داخل فترة مقفلة','total_amount':100,'cash_amount':100,
                'revenue_account_code':activity['revenue_account_code']},None,self.path)

if __name__=='__main__': unittest.main()
