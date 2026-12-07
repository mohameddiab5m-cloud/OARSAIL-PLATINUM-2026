import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class IncomeStatementTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'income.sqlite'
        db.initialize(self.path)
        import security_adapter
        with db.get_connection(self.path) as c:
            security_adapter.create_first_admin(c,'admin_test','مدير','TestPass#2026Strong')
            row=c.execute("SELECT activity_id,revenue_account_code FROM activities WHERE activity_name='KAYAKING'").fetchone()
            self.activity_id=row['activity_id']; self.revenue_account=row['revenue_account_code']
    def tearDown(self): self.tmp.cleanup()
    def test_period_income_statement_uses_posted_entries_only(self):
        db.add_revenue({'revenue_date':'2026-11-05','activity_id':self.activity_id,'description':'إيراد خارج الفترة',
            'total_amount':700,'cash_amount':700,'bank_amount':0,'vodafone_amount':0,'waffarha_amount':0,
            'revenue_account_code':self.revenue_account},1,self.path)
        db.add_revenue({'revenue_date':'2026-11-12','activity_id':self.activity_id,'description':'إيراد الفترة',
            'total_amount':1000,'cash_amount':1000,'bank_amount':0,'vodafone_amount':0,'waffarha_amount':0,
            'revenue_account_code':self.revenue_account},1,self.path)
        db.add_expense({'expense_date':'2026-11-13','description':'مصروف الفترة','amount':250,
            'cash_amount':250,'bank_amount':0,'vodafone_amount':0,'other_bank_amount':0,
            'expense_account_code':'6200'},1,self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO journal_entries(journal_date,transaction_type,description,is_posted) VALUES('2026-11-14','TEST','غير مرحل',0)")
            jid=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            c.execute("INSERT INTO journal_lines(journal_id,account_code,debit,credit) VALUES(?,?,?,?)",(jid,'101',999,0))
            c.execute("INSERT INTO journal_lines(journal_id,account_code,debit,credit) VALUES(?,?,?,?)",(jid,self.revenue_account,0,999))
        report=db.income_statement('2026-11-10','2026-11-30',self.path)
        self.assertEqual(report['total_revenue'],1000)
        self.assertEqual(report['total_expenses'],250)
        self.assertEqual(report['net_profit'],750)
    def test_accepts_historical_dates_and_rejects_reversed_range(self):
        report=db.income_statement('2024-01-01','2024-12-31',self.path)
        self.assertEqual(report['date_from'],'2024-01-01')
        with self.assertRaises(ValueError): db.income_statement('2026-11-20','2026-11-01',self.path)

if __name__=='__main__': unittest.main()
