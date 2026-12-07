import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class OriginalJournalCancellationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/"stage46.sqlite"
        db.initialize(self.path)
        import security_adapter as security
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,"stage46_admin","مدير المرحلة 46","Stage46Pass#2026")
            activity=c.execute("SELECT activity_id,revenue_account_code FROM activities WHERE activity_name='KAYAKING'").fetchone()
        self.source=db.add_revenue({"revenue_date":"2026-11-10","activity_id":activity["activity_id"],"description":"إيراد اختبار",
            "total_amount":320,"cash_amount":320,"bank_amount":0,"vodafone_amount":0,"waffarha_amount":0,
            "revenue_account_code":activity["revenue_account_code"]},1,self.path)
        with db.get_connection(self.path) as c:
            self.jid=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='REVENUE' AND reference_id=?",(self.source,)).fetchone()[0]
    def tearDown(self): self.tmp.cleanup()
    def test_cancel_deactivates_original_without_reversal(self):
        result=db.reverse_journal_entry(self.jid,"2026-11-14","إلغاء القيد الخاطئ",1,self.path)
        self.assertIsNone(result['reversal_journal_id'])
        with db.get_connection(self.path) as c:
            row=c.execute("SELECT journal_date,is_posted FROM journal_entries WHERE journal_id=?",(self.jid,)).fetchone()
            self.assertEqual((row['journal_date'],row['is_posted']),('2026-11-10',0))
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='REVERSAL'").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_cancellations WHERE original_journal_id=?",(self.jid,)).fetchone()[0],1)
    def test_duplicate_cancellation_is_blocked(self):
        db.reverse_journal_entry(self.jid,"2026-11-14","سبب",1,self.path)
        with self.assertRaisesRegex(ValueError,"غير نشط بالفعل"):
            db.reverse_journal_entry(self.jid,"2026-11-15","سبب آخر",1,self.path)
    def test_closed_period_original_is_blocked(self):
        db.close_accounting_period("2026-11-10","2026-11-10",1,"إغلاق اختبار",self.path)
        with self.assertRaisesRegex(ValueError,"فترة محاسبية مغلقة"):
            db.reverse_journal_entry(self.jid,"2026-11-14","سبب",1,self.path)
    def test_unbalanced_original_is_blocked(self):
        with db.get_connection(self.path) as c:
            c.execute("DELETE FROM journal_lines WHERE journal_id=?",(self.jid,))
            c.execute("INSERT INTO journal_lines(journal_id,account_code,debit,credit) VALUES(?,?,?,?)",(self.jid,"101",320,0))
        with self.assertRaisesRegex(ValueError,"غير متوازن"):
            db.reverse_journal_entry(self.jid,"2026-11-14","سبب",1,self.path)
    def test_invalid_date_and_missing_reason_are_blocked(self):
        with self.assertRaisesRegex(ValueError,"سبب إلغاء"):
            db.reverse_journal_entry(self.jid,"2026-11-14"," ",1,self.path)
        with self.assertRaisesRegex(ValueError,"تاريخ الإلغاء غير صحيح"):
            db.reverse_journal_entry(self.jid,"14/11/2026","سبب",1,self.path)

if __name__ == "__main__": unittest.main()
