import sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage398SoftFinancialCancellationTests(unittest.TestCase):
    def setUp(self):
        self.td=tempfile.TemporaryDirectory(); self.path=Path(self.td.name)/'db.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT OR IGNORE INTO activities(activity_name,revenue_account_code) VALUES('KAYAKING','402')")
            c.execute("INSERT OR IGNORE INTO expense_categories(category_name,expense_account_code) VALUES('اختبار Stage398','6200')")
            c.commit()
    def tearDown(self): self.td.cleanup()
    def test_revenue_cancel_keeps_source_journal_lines_and_audit(self):
        with db.get_connection(self.path) as c: aid=c.execute("SELECT activity_id FROM activities WHERE activity_name='KAYAKING'").fetchone()[0]
        rid=db.add_revenue({'revenue_date':'2026-06-11','activity_id':aid,'total_amount':100,'cash_amount':100,'revenue_account_code':'402'},None,self.path)
        with db.get_connection(self.path) as c:
            jid=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='REVENUE' AND reference_id=?",(rid,)).fetchone()[0]
            lines=c.execute("SELECT COUNT(*) FROM journal_lines WHERE journal_id=?",(jid,)).fetchone()[0]
        result=db.delete_financial_source('REVENUE',rid,None,self.path,reason='اختبار إلغاء')
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT is_cancelled FROM revenues WHERE revenue_id=?',(rid,)).fetchone()[0],1)
            self.assertEqual(c.execute('SELECT is_posted FROM journal_entries WHERE journal_id=?',(jid,)).fetchone()[0],0)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM journal_lines WHERE journal_id=?',(jid,)).fetchone()[0],lines)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='REVERSAL' AND reference_id=?",(rid,)).fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM financial_source_cancellations WHERE source_type='REVENUE' AND source_id=?",(rid,)).fetchone()[0],1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM audit_log WHERE action='CANCEL_IN_PLACE' AND object_id=?",(rid,)).fetchone()[0],1)
        self.assertTrue(result['cancelled'])
    def test_expense_cancel_keeps_original_record_and_journal(self):
        with db.get_connection(self.path) as c: cat=c.execute("SELECT category_id,expense_account_code FROM expense_categories WHERE category_name='اختبار Stage398'").fetchone()
        eid=db.add_expense({'expense_date':'2026-06-11','category_id':cat['category_id'],'description':'اختبار مصروف','amount':25,'cash_amount':25,'expense_account_code':cat['expense_account_code']},None,self.path)
        with db.get_connection(self.path) as c: jid=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='EXPENSE' AND reference_id=?",(eid,)).fetchone()[0]
        db.delete_financial_source('EXPENSE',eid,None,self.path,reason='إلغاء اختبار')
        with db.get_connection(self.path) as c:
            self.assertIsNotNone(c.execute('SELECT 1 FROM expenses WHERE expense_id=?',(eid,)).fetchone())
            self.assertEqual(c.execute('SELECT is_cancelled FROM expenses WHERE expense_id=?',(eid,)).fetchone()[0],1)
            self.assertEqual(c.execute('SELECT is_posted FROM journal_entries WHERE journal_id=?',(jid,)).fetchone()[0],0)
            self.assertGreater(c.execute('SELECT COUNT(*) FROM journal_lines WHERE journal_id=?',(jid,)).fetchone()[0],0)
    def test_subscription_cancel_retains_attendance_and_original_journal(self):
        with db.get_connection(self.path) as c:
            plan=c.execute('SELECT plan_id FROM subscription_plans LIMIT 1').fetchone()
            if not plan:
                c.execute("INSERT INTO subscription_plans(plan_name,sessions_count,price,validity_days) VALUES('اختبار',5,500,30)")
                plan_id=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            else: plan_id=plan[0]
            c.execute("INSERT INTO subscription_sales(sale_date,plan_id,customer_name,amount,payment_method,payment_account_code) VALUES('2026-06-11',?,'عميل اختبار',500,'Cash','101')",(plan_id,))
            sid=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            c.execute("INSERT INTO subscription_attendance(sale_id,attendance_date,activity_name) VALUES(?,'2026-06-12','ROWING')",(sid,))
            db.post_journal(c,'2026-06-11','SUBSCRIPTION',sid,'اشتراك اختبار',[('101',500,0),('404',0,500)],None)
            jid=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='SUBSCRIPTION' AND reference_id=?",(sid,)).fetchone()[0]
        result=db.delete_subscription_sale(sid,None,self.path,reason='إلغاء اشتراك للاختبار')
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT status FROM subscription_sales WHERE sale_id=?",(sid,)).fetchone()[0],'CANCELLED')
            self.assertEqual(c.execute('SELECT is_posted FROM journal_entries WHERE journal_id=?',(jid,)).fetchone()[0],0)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM journal_lines WHERE journal_id=?',(jid,)).fetchone()[0],2)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM subscription_attendance WHERE sale_id=?',(sid,)).fetchone()[0],1)
        self.assertTrue(result['cancelled'])
    def test_report_summary_excludes_cancelled_revenue_and_expense(self):
        with db.get_connection(self.path) as c: aid=c.execute("SELECT activity_id FROM activities WHERE activity_name='KAYAKING'").fetchone()[0]
        rid=db.add_revenue({'revenue_date':'2026-06-11','activity_id':aid,'total_amount':100,'cash_amount':100,'revenue_account_code':'402'},None,self.path)
        with db.get_connection(self.path) as c: cat=c.execute("SELECT category_id,expense_account_code FROM expense_categories WHERE category_name='اختبار Stage398'").fetchone()
        eid=db.add_expense({'expense_date':'2026-06-11','category_id':cat['category_id'],'description':'مصروف اختبار','amount':30,'cash_amount':30,'expense_account_code':cat['expense_account_code']},None,self.path)
        db.delete_financial_source('REVENUE',rid,None,self.path,reason='اختبار استبعاد')
        db.delete_financial_source('EXPENSE',eid,None,self.path,reason='اختبار استبعاد')
        summary=db.report_summary('2026-06-01','2026-06-30',self.path)
        self.assertEqual(summary['activity_collections'],0)
        self.assertEqual(summary['expenses'],0)

    def test_revenue_with_collection_is_blocked_without_changes(self):
        with db.get_connection(self.path) as c: aid=c.execute("SELECT activity_id FROM activities WHERE activity_name='KAYAKING'").fetchone()[0]
        rid=db.add_revenue({'revenue_date':'2026-06-11','activity_id':aid,'total_amount':100,'cash_amount':80,'waffarha_amount':20,'revenue_account_code':'402'},None,self.path)
        db.add_waffarha_collection({'collection_date':'2026-06-12','revenue_id':rid,'amount':18,'bank_account_code':'102'},None,self.path)
        with self.assertRaisesRegex(ValueError,'تحصيلات وافرها'):
            db.delete_financial_source('REVENUE',rid,None,self.path,reason='محاولة')
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT is_cancelled FROM revenues WHERE revenue_id=?',(rid,)).fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM financial_source_cancellations WHERE source_type='REVENUE' AND source_id=?",(rid,)).fetchone()[0],0)

if __name__=='__main__': unittest.main()
