import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage53ReceptionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"stage53.sqlite"
        db.initialize(self.path)
        import security_adapter as security
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,"stage53_admin","مدير المرحلة 53","Stage53Pass#2026Strong")
            self.user_id=c.execute("SELECT user_id FROM users WHERE username='stage53_admin'").fetchone()[0]
            c.execute("INSERT INTO customers(customer_name,phone) VALUES('عميل استقبال','01012345678')")
            self.customer_id=c.execute("SELECT last_insert_rowid()").fetchone()[0]
            self.activity=c.execute("SELECT activity_id,revenue_account_code FROM activities WHERE activity_name='KAYAKING'").fetchone()
    def tearDown(self):
        self.tmp.cleanup()

    def test_reception_revenue_creates_customer_linked_reservation_and_balanced_journal(self):
        result=db.add_reception_revenue({
            "operation_date":"2026-11-15","customer_id":self.customer_id,
            "activity_id":self.activity["activity_id"],"participants":3,"total_amount":300,
            "operation_type":"Yacht Drive","description":"Yacht Drive – عميل استقبال",
            "cash_amount":100,"bank_amount":100,"vodafone_amount":0,"waffarha_amount":100
        },self.user_id,self.path)
        with db.get_connection(self.path) as c:
            reservation=c.execute("SELECT * FROM reservations WHERE reservation_id=?",(result["reservation_id"],)).fetchone()
            revenue=c.execute("SELECT * FROM revenues WHERE revenue_id=?",(result["revenue_id"],)).fetchone()
            self.assertEqual(reservation["customer_id"],self.customer_id)
            self.assertEqual(reservation["participants"],3)
            self.assertEqual(revenue["reservation_id"],result["reservation_id"])
            self.assertEqual(revenue["customer_name"],"عميل استقبال")
            totals=c.execute("""SELECT ROUND(SUM(l.debit),2) d,ROUND(SUM(l.credit),2) cr
                FROM journal_entries j JOIN journal_lines l USING(journal_id)""").fetchone()
            self.assertEqual(totals["d"],totals["cr"])

    def test_reception_payment_mismatch_rolls_back_reservation_and_revenue(self):
        with self.assertRaises(ValueError):
            db.add_reception_revenue({
                "operation_date":"2026-11-15","customer_id":self.customer_id,
                "activity_id":self.activity["activity_id"],"participants":2,"total_amount":200,
                "cash_amount":100,"bank_amount":50,"vodafone_amount":0,"waffarha_amount":0
            },self.user_id,self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM reservations").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM revenues").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries").fetchone()[0],0)

    def test_reception_ui_is_initial_screen_and_contains_all_six_activities(self):
        source=(Path(__file__).resolve().parents[1]/"src"/"app.py").read_text(encoding="utf-8")
        self.assertIn('self.dashboard()',source)
        self.assertIn('("استقبال العملاء","➕",lambda:self.open_workspace_page("استقبال العملاء","reception"))',source)
        self.assertIn('KAYAKING – الكاياك',source)
        self.assertIn('ROWING – التجديف',source)
        self.assertIn('ERGOMETER – جهاز التجديف',source)
        self.assertIn('LANCH – اللانش',source)
        self.assertIn('SUP – التجديف باللوح',source)
        self.assertIn('YOGA – اليوجا',source)
        # Stage 131 replaced the single-method selector with split collection
        # fields, so verify the live multi-channel UI rather than the retired list.
        self.assertIn('توزيع التحصيل (يمكن استخدام أكثر من وسيلة)',source)
        for label,key in [("نقدي","cash_amount"),("بنك / تحويل بنكي","bank_amount"),
                          ("فودافون كاش","vodafone_amount"),("وفرها","waffarha_amount")]:
            self.assertIn(f'("{label}","{key}")',source)
        self.assertIn('self.reception_rowing_menu',source)

if __name__=="__main__":
    unittest.main()
