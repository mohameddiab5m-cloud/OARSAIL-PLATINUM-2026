import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import database as db

class JournalReversalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"stage46.sqlite"
        db.initialize(self.path)
        import security_adapter as security
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,"stage46_admin","مدير المرحلة 46","Stage46Pass#2026")
            activity=c.execute("SELECT activity_id,revenue_account_code FROM activities WHERE activity_name='KAYAKING'").fetchone()
        self.original=db.add_revenue({"revenue_date":"2026-11-10","activity_id":activity["activity_id"],"description":"إيراد اختبار",
            "total_amount":320,"cash_amount":320,"bank_amount":0,"vodafone_amount":0,"waffarha_amount":0,
            "revenue_account_code":activity["revenue_account_code"]},1,self.path)
        with db.get_connection(self.path) as c:
            self.jid=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='REVENUE' AND reference_id=?",(self.original,)).fetchone()[0]
    def tearDown(self): self.tmp.cleanup()
    def test_reversal_swaps_debit_credit_and_preserves_original(self):
        before=db.journal_correction_history(path=self.path)
        result=db.reverse_journal_entry(self.jid,"2026-11-14","تصحيح تسجيل تجريبي",1,self.path)
        self.assertEqual(result["amount"],320)
        with db.get_connection(self.path) as c:
            original=c.execute("SELECT * FROM journal_entries WHERE journal_id=?",(self.jid,)).fetchone()
            reversal=c.execute("SELECT * FROM journal_entries WHERE journal_id=?",(result["reversal_journal_id"],)).fetchone()
            self.assertEqual(original["journal_date"],"2026-11-10")
            self.assertEqual(original["is_posted"],1)
            self.assertEqual(reversal["transaction_type"],"REVERSAL")
            old=[tuple(x) for x in c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=? ORDER BY line_id",(self.jid,))]
            new=[tuple(x) for x in c.execute("SELECT account_code,credit,debit FROM journal_lines WHERE journal_id=? ORDER BY line_id",(result["reversal_journal_id"],))]
            self.assertEqual(old,new)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_corrections").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM audit_log WHERE action='REVERSE_JOURNAL'").fetchone()[0],1)
        self.assertEqual(len(db.journal_correction_history(self.jid,self.path)),1)
    def test_duplicate_reversal_is_blocked(self):
        db.reverse_journal_entry(self.jid,"2026-11-14","سبب",1,self.path)
        with self.assertRaisesRegex(ValueError,"سبق عكس"):
            db.reverse_journal_entry(self.jid,"2026-11-15","سبب آخر",1,self.path)
    def test_closed_period_reversal_is_blocked(self):
        db.close_accounting_period("2026-11-14","2026-11-30",1,"إغلاق اختبار",self.path)
        with self.assertRaisesRegex(ValueError,"فترة محاسبية مغلقة"):
            db.reverse_journal_entry(self.jid,"2026-11-15","سبب",1,self.path)
    def test_unbalanced_original_is_blocked(self):
        with db.get_connection(self.path) as c:
            c.execute("DELETE FROM journal_lines WHERE journal_id=?",(self.jid,))
            c.execute("INSERT INTO journal_lines(journal_id,account_code,debit,credit) VALUES(?,?,?,?)",(self.jid,"101",320,0))
            c.execute("INSERT INTO journal_lines(journal_id,account_code,debit,credit) VALUES(?,?,?,?)",(self.jid,"402",0,300))
        with self.assertRaisesRegex(ValueError,"غير متوازن"):
            db.reverse_journal_entry(self.jid,"2026-11-14","سبب",1,self.path)
    def test_invalid_date_and_missing_reason_are_blocked(self):
        with self.assertRaisesRegex(ValueError,"سبب عكس"):
            db.reverse_journal_entry(self.jid,"2026-11-14"," ",1,self.path)
        with self.assertRaisesRegex(ValueError,"تاريخ العكس غير صحيح"):
            db.reverse_journal_entry(self.jid,"14/11/2026","سبب",1,self.path)
    def test_reversal_journal_is_balanced_and_net_effect_is_zero(self):
        result=db.reverse_journal_entry(self.jid,"2026-11-14","إلغاء القيد الخاطئ",1,self.path)
        control=db.posted_period_control("2026-11-10","2026-11-14",self.path)
        self.assertAlmostEqual(control["total_debit"],control["total_credit"],places=2)
        with db.get_connection(self.path) as c:
            row=c.execute("SELECT SUM(debit),SUM(credit) FROM journal_lines WHERE journal_id=?",(result["reversal_journal_id"],)).fetchone()
            self.assertAlmostEqual(row[0],row[1],places=2)

if __name__ == "__main__": unittest.main()
