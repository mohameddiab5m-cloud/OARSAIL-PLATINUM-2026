import sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class SafeSourceCancellationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'db.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('tester','Test','00','00','admin')")
            self.uid=c.execute("SELECT user_id FROM users WHERE username='tester'").fetchone()[0]
            db.post_journal(c,'2026-11-01','OPENING_TEST',1,'رصيد افتتاحي للاختبار',[('101',100,0),('102',0,100)],self.uid)
    def tearDown(self): self.tmp.cleanup()
    def test_platform_service_cancel_deactivates_original_journal_and_keeps_source(self):
        sid=db.add_institutional_service({'platform_code':'TALABAT','service_date':'2026-11-10','external_reference':'S1','description':'test','gross_amount':100,'commission_amount':10},self.uid,self.path)
        result=db.cancel_financial_source('PLATFORM_SERVICE',sid,'2026-11-11','بيانات خاطئة',self.uid,self.path)
        self.assertEqual(result['reversal_journals'],[])
        self.assertEqual(len(result['original_journal_ids']),1)
        with db.get_connection(self.path) as c:
            self.assertIsNotNone(c.execute('SELECT 1 FROM institutional_services WHERE service_id=?',(sid,)).fetchone())
            self.assertEqual(c.execute("SELECT is_posted FROM journal_entries WHERE transaction_type='INSTITUTIONAL_SERVICE' AND reference_id=?",(sid,)).fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='REVERSAL'").fetchone()[0],0)
        with self.assertRaisesRegex(ValueError,'ملغاة بالفعل'):
            db.cancel_financial_source('PLATFORM_SERVICE',sid,'2026-11-12','تكرار',self.uid,self.path)
    def test_service_cannot_be_cancelled_before_child_collection(self):
        sid=db.add_institutional_service({'platform_code':'TALABAT','service_date':'2026-11-10','external_reference':'S-CHILD','description':'test','gross_amount':100,'commission_amount':10},self.uid,self.path)
        cid=db.add_institutional_collection({'service_id':sid,'collection_date':'2026-11-10','amount':45,'bank_account_code':'102'},self.uid,self.path)
        with self.assertRaisesRegex(ValueError,'التحصيلات التابعة لها'):
            db.cancel_financial_source('PLATFORM_SERVICE',sid,'2026-11-11','إلغاء الخدمة',self.uid,self.path)
        # The failed parent cancellation must not have created any reversal.
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='REVERSAL'").fetchone()[0],0)
        db.cancel_financial_source('PLATFORM_COLLECTION',cid,'2026-11-11','إلغاء التحصيل',self.uid,self.path)
        result=db.cancel_financial_source('PLATFORM_SERVICE',sid,'2026-11-11','إلغاء الخدمة بعد التحصيل',self.uid,self.path)
        self.assertEqual(result['reversal_journals'],[])

    def test_transfer_cancel_deactivates_original_and_preserves_source(self):
        tid=db.add_transfer({'transfer_date':'2026-11-10','from_account_code':'101','to_account_code':'102','amount':25,'description':'تحويل'},self.uid,self.path)
        result=db.cancel_financial_source('TRANSFER',tid,'2026-11-11','تحويل خاطئ',self.uid,self.path)
        self.assertEqual(result['reversal_journals'],[])
        with db.get_connection(self.path) as c:
            self.assertIsNotNone(c.execute('SELECT 1 FROM account_transfers WHERE transfer_id=?',(tid,)).fetchone())
    def test_refund_cancel_deactivates_original_and_preserves_source(self):
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO refunds(refund_date,source_type,source_id,amount,payment_account_code,reason,created_by) VALUES('2026-11-10','REVENUE',999,10,'101','test',?)",(self.uid,))
            rid=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            db.post_journal(c,'2026-11-10','REFUND',rid,'مردود اختبار',[('408',10,0),('101',0,10)],self.uid)
        db.cancel_financial_source('REFUND',rid,'2026-11-11','مردود خاطئ',self.uid,self.path)
        with db.get_connection(self.path) as c:
            self.assertIsNotNone(c.execute('SELECT 1 FROM refunds WHERE refund_id=?',(rid,)).fetchone())
    def test_closed_period_and_missing_reason_block_without_partial_writes(self):
        tid=db.add_transfer({'transfer_date':'2026-11-10','from_account_code':'101','to_account_code':'102','amount':25},self.uid,self.path)
        db.close_accounting_period('2026-11-11','2026-11-30',self.uid,'close',self.path)
        with self.assertRaisesRegex(ValueError,'سبب الإلغاء'):
            db.cancel_financial_source('TRANSFER',tid,'2026-11-11',' ',self.uid,self.path)
        with self.assertRaisesRegex(ValueError,'فترة محاسبية مغلقة'):
            db.cancel_financial_source('TRANSFER',tid,'2026-11-12','سبب',self.uid,self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='REVERSAL'").fetchone()[0],0)

if __name__=='__main__': unittest.main()
