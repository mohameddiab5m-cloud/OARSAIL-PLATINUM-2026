import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage321LinkedKayakDeletionTests(unittest.TestCase):
    def setUp(self):
        self.td=tempfile.TemporaryDirectory(); self.path=Path(self.td.name)/'live.sqlite'
        self.backups=Path(self.td.name)/'backups'; self.patch=patch.object(db,'BACKUP_DIR',self.backups); self.patch.start()
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO captains(captain_name) VALUES('كابتن حذف 321')")
            self.captain=c.execute("SELECT captain_id FROM captains WHERE captain_name='كابتن حذف 321'").fetchone()[0]
            c.execute("INSERT INTO customers(customer_name,phone) VALUES('عميل حذف 321','01000000000')")
            self.customer=c.execute("SELECT customer_id FROM customers WHERE customer_name='عميل حذف 321'").fetchone()[0]
            self.activity=c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()[0]
    def tearDown(self): self.patch.stop(); self.td.cleanup()
    def make_operation(self):
        result=db.add_reception_revenue({'operation_date':'2026-11-15','customer_id':self.customer,'activity_id':self.activity,'participants':2,'total_amount':200,'operation_type':'Yacht Drive','description':'اختبار حذف عملية','cash_amount':200},None,self.path)
        rid=result['revenue_id']
        db.record_kayak_captain_rates(rid,'Yacht Drive',2,[self.captain],None,self.path,captain_rates={str(self.captain):60})
        return rid
    def test_cancel_operation_keeps_assignments_paid_wages_and_original_wage_journal(self):
        rid=self.make_operation()
        with db.get_connection(self.path) as c:
            assignment=c.execute('SELECT assignment_id,wage_journal_id FROM kayak_operation_captains WHERE revenue_id=?',(rid,)).fetchone()
            payment=c.execute("SELECT payment_id,amount FROM captain_payments WHERE revenue_id=? AND wage_type='KAYAK_DAILY'",(rid,)).fetchone()
            self.assertIsNotNone(payment)
            wage_journal=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='KAYAK_WAGE_SETTLEMENT' AND reference_id=?",(payment['payment_id'],)).fetchone()
        result=db.delete_financial_source('REVENUE',rid,None,self.path,reason="إلغاء إيراد اختباري")
        with db.get_connection(self.path) as c:
            self.assertIsNotNone(c.execute('SELECT 1 FROM revenues WHERE revenue_id=? AND is_cancelled=1',(rid,)).fetchone())
            self.assertIsNotNone(c.execute('SELECT 1 FROM kayak_operation_captains WHERE revenue_id=?',(rid,)).fetchone())
            self.assertIsNone(assignment['wage_journal_id'])
            self.assertIsNotNone(c.execute('SELECT 1 FROM journal_entries WHERE journal_id=? AND is_posted=1',(wage_journal['journal_id'],)).fetchone())
            self.assertIsNone(c.execute("SELECT 1 FROM journal_entries WHERE transaction_type='CAPTAIN_PAYMENT_CANCELLATION' AND reference_id=?",(payment['payment_id'],)).fetchone())
            self.assertEqual(c.execute("SELECT COUNT(*) FROM audit_log WHERE action='CANCEL_IN_PLACE' AND object_id=?",(rid,)).fetchone()[0],1)
        self.assertEqual(result['journal_count'],1)
        self.assertTrue(Path(result['backup_path']).exists())

    def test_cancel_operation_does_not_reverse_matching_cash_payout(self):
        rid=self.make_operation()
        with db.get_connection(self.path) as c:
            payment_id=int(c.execute("SELECT payment_id FROM captain_payments WHERE revenue_id=? AND wage_type='KAYAK_DAILY'",(rid,)).fetchone()[0])
            wage_journal=int(c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='KAYAK_WAGE_SETTLEMENT' AND reference_id=?",(payment_id,)).fetchone()[0])
        result=db.delete_financial_source('REVENUE',rid,None,self.path)
        with db.get_connection(self.path) as c:
            self.assertIsNotNone(c.execute('SELECT 1 FROM captain_payments WHERE payment_id=?',(payment_id,)).fetchone())
            self.assertIsNotNone(c.execute('SELECT 1 FROM journal_entries WHERE journal_id=? AND is_posted=1',(wage_journal,)).fetchone())
            self.assertIsNone(c.execute("SELECT 1 FROM captain_payment_cancellations WHERE payment_id=?",(payment_id,)).fetchone())
        self.assertTrue(Path(result['backup_path']).exists())

    def test_cancel_one_operation_does_not_affect_other_operation_payout(self):
        first_id=self.make_operation()
        second=db.add_reception_revenue({'operation_date':'2026-11-15','customer_id':self.customer,'activity_id':self.activity,'participants':2,'total_amount':200,'operation_type':'Yacht Drive','description':'عملية صحيحة أخرى','cash_amount':200},None,self.path)
        db.record_kayak_captain_rates(second['revenue_id'],'Yacht Drive',2,[self.captain],None,self.path,captain_rates={str(self.captain):40})
        with db.get_connection(self.path) as c:
            first_payment=int(c.execute("SELECT payment_id FROM captain_payments WHERE revenue_id=? AND wage_type='KAYAK_DAILY'",(first_id,)).fetchone()[0])
            second_payment=int(c.execute("SELECT payment_id FROM captain_payments WHERE revenue_id=? AND wage_type='KAYAK_DAILY'",(second['revenue_id'],)).fetchone()[0])
        db.delete_financial_source('REVENUE',first_id,None,self.path)
        with db.get_connection(self.path) as c:
            self.assertIsNotNone(c.execute('SELECT 1 FROM revenues WHERE revenue_id=? AND is_cancelled=0',(second['revenue_id'],)).fetchone())
            self.assertIsNotNone(c.execute('SELECT 1 FROM captain_payments WHERE payment_id=?',(second_payment,)).fetchone())
            self.assertIsNone(c.execute('SELECT 1 FROM captain_payment_cancellations WHERE payment_id=?',(second_payment,)).fetchone())
            self.assertIsNotNone(c.execute('SELECT 1 FROM captain_payments WHERE payment_id=?',(first_payment,)).fetchone())

if __name__=='__main__': unittest.main()
