import sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as security

class Stage60AccountingCloseTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'close.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'close_admin','مدير الإقفال','Stage60Pass#2026')
            self.user=c.execute("SELECT user_id FROM users WHERE username='close_admin'").fetchone()[0]
    def tearDown(self): self.tmp.cleanup()

    def test_checked_close_rejects_missing_captain_rates(self):
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO customers(customer_name) VALUES('عميل')")
            customer=c.execute("SELECT customer_id FROM customers WHERE customer_name='عميل'").fetchone()[0]
            activity=c.execute("SELECT activity_id FROM activities WHERE activity_name='KAYAKING'").fetchone()[0]
        reservation=db.add_reservation({"reservation_date":"2026-11-15","participants":2,"total_amount":200,
            "customer_id":customer,"activity_id":activity,"booking_type":"INDIVIDUAL","status":"CONFIRMED"},self.user,self.path)
        db.add_reception_revenue({"reservation_id":reservation,"operation_date":"2026-11-15","customer_id":customer,
            "activity_id":activity,"participants":2,"total_amount":200,"cash_amount":200},self.user,self.path)
        with self.assertRaisesRegex(ValueError,'إيرادات كاياك بلا أجور كباتن'):
            db.close_accounting_period_checked('2026-11-15','2026-11-15',self.user,'إقفال اختبار',self.path)

    def test_checked_close_succeeds_for_clean_period_and_locks_posting(self):
        pid=db.close_accounting_period_checked('2026-11-15','2026-11-15',self.user,'إقفال اختبار',self.path)
        self.assertGreater(pid,0)
        with db.get_connection(self.path) as c:
            with self.assertRaisesRegex(ValueError,'فترة محاسبية مغلقة'):
                db.post_journal(c,'2026-11-15','TEST',1,'قيد بعد الإقفال',[('101',10,0),('401',0,10)],self.user)

    def test_reopening_period_allows_new_posting_and_is_audited(self):
        pid=db.close_accounting_period_checked('2026-11-15','2026-11-15',self.user,'إقفال اختبار',self.path)
        db.reopen_accounting_period(pid,self.user,'تصحيح مستند',self.path)
        with db.get_connection(self.path) as c:
            jid=db.post_journal(c,'2026-11-15','TEST',1,'قيد بعد إعادة الفتح',[('101',10,0),('401',0,10)],self.user)
            self.assertGreater(jid,0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM audit_log WHERE action='REOPEN_ACCOUNTING_PERIOD'").fetchone()[0],1)

    def test_stage60_ui_exposes_close_and_reopen_controls(self):
        app=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('def day_close_page',app)
        self.assertIn('close_accounting_period_checked',app)
        self.assertIn('إقفال الفترة بعد المراجعة',app)
        self.assertIn('إعادة فتح الفترة المحددة',app)

if __name__=='__main__': unittest.main()
