import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class CollectionReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'reconcile.sqlite'
        db.initialize(self.path)
        import security_adapter
        with db.get_connection(self.path) as c:
            security_adapter.create_first_admin(c, 'admin_test', 'مدير', 'TestPass#2026Strong')
            activity = c.execute("SELECT activity_id,revenue_account_code FROM activities WHERE activity_name='KAYAKING'").fetchone()
            self.activity_id, self.revenue_account = activity['activity_id'], activity['revenue_account_code']
            self.captain_id = c.execute("INSERT INTO captains(captain_name) VALUES('كابتن اختبار') RETURNING captain_id").fetchone()[0]
    def tearDown(self): self.tmp.cleanup()

    def test_reconciliation_matches_revenue_expense_and_refund(self):
        rid = db.add_revenue({'revenue_date':'2026-11-10','activity_id':self.activity_id,'total_amount':1000,
            'cash_amount':300,'bank_amount':300,'vodafone_amount':200,'waffarha_amount':200,
            'revenue_account_code':self.revenue_account}, 1, self.path)
        db.add_waffarha_collection({'collection_date':'2026-11-11','revenue_id':rid,'amount':180,'bank_account_code':'102'},1,self.path)
        db.add_expense({'expense_date':'2026-11-11','description':'مصروف اختبار','amount':100,
            'cash_amount':50,'bank_amount':25,'vodafone_amount':25,'other_bank_amount':0,
            'expense_account_code':'6200'},1,self.path)
        db.add_refund({'refund_date':'2026-11-12','source_type':'REVENUE','source_id':rid,'amount':50,'payment_account_code':'101'},1,self.path)
        rows = {r['account_code']:r for r in db.collection_account_reconciliation('2026-11-01','2026-11-30',self.path)}
        self.assertEqual(rows['101']['source_net'], rows['101']['posted_net'])
        self.assertEqual(rows['102']['source_net'], rows['102']['posted_net'])
        self.assertEqual(rows['104']['source_net'], rows['104']['posted_net'])
        self.assertTrue(all(abs(r['difference']) < 0.01 for r in rows.values()))

    def test_report_is_read_only_and_ignores_unposted_journals(self):
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO journal_entries(journal_date,transaction_type,description,is_posted) VALUES('2026-11-10','TEST','غير مرحل',0)")
            jid = c.execute('SELECT last_insert_rowid()').fetchone()[0]
            c.execute("INSERT INTO journal_lines(journal_id,account_code,debit,credit) VALUES(?,?,?,?)",(jid,'101',999,0))
            before = c.execute('SELECT COUNT(*) FROM journal_entries').fetchone()[0]
        rows = db.collection_account_reconciliation('2026-11-01','2026-11-30',self.path)
        with db.get_connection(self.path) as c:
            after = c.execute('SELECT COUNT(*) FROM journal_entries').fetchone()[0]
        self.assertEqual(before, after)
        self.assertEqual(next(r for r in rows if r['account_code']=='101')['posted_net'], 0)

if __name__ == '__main__': unittest.main()
