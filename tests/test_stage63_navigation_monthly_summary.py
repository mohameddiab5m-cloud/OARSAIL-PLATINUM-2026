import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as security

class Stage63MonthlySummaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"stage63.sqlite"
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,"stage63_admin","مدير","Stage63Strong#2026")
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage63_admin'").fetchone()[0]
            self.activity=c.execute("SELECT activity_id FROM activities WHERE activity_name='KAYAKING'").fetchone()[0]
    def tearDown(self):
        self.tmp.cleanup()

    def add_waffarha_revenue(self, day, amount):
        return db.add_revenue({
            "revenue_date":day,"activity_id":self.activity,"description":"مستحق وفرها",
            "customer_name":"عميل اختبار","total_amount":amount,"cash_amount":0,
            "bank_amount":0,"vodafone_amount":0,"waffarha_amount":amount,
            "revenue_account_code":"402"
        },self.user,self.path)

    def test_selected_june_period_shows_june_waffarha_receivable_not_current_month(self):
        june_id=self.add_waffarha_revenue("2026-06-11",700)
        self.add_waffarha_revenue("2026-07-05",900)
        db.add_waffarha_collection({"collection_date":"2026-06-20","revenue_id":june_id,"amount":200},self.user,self.path)
        june=db.waffarha_outstanding_for_period("2026-06-01","2026-06-30",self.path)
        july=db.waffarha_outstanding_for_period("2026-07-01","2026-07-31",self.path)
        self.assertEqual(june,430)
        self.assertEqual(july,810)

    def test_later_collection_does_not_rewrite_historical_month_end_summary(self):
        june_id=self.add_waffarha_revenue("2026-06-11",700)
        db.add_waffarha_collection({"collection_date":"2026-07-02","revenue_id":june_id,"amount":300},self.user,self.path)
        june_as_at_month_end=db.waffarha_outstanding_for_period("2026-06-01","2026-06-30",self.path)
        july_generated=db.waffarha_outstanding_for_period("2026-07-01","2026-07-31",self.path)
        self.assertEqual(june_as_at_month_end,630)
        self.assertEqual(july_generated,0)

    def test_home_navigation_and_month_selectors_are_in_all_workspace_header_and_summary(self):
        app=(Path(__file__).resolve().parents[1]/"src"/"app.py").read_text(encoding="utf-8")
        self.assertIn("العودة إلى القائمة الرئيسية",app)
        self.assertIn("month_box=ttk.Combobox",app)
        self.assertIn("year_box=ttk.Combobox",app)
        self.assertIn("waffarha_outstanding_for_period",app)
        self.assertNotIn('note="تنبيه: الاستيراد',app)

if __name__=="__main__":
    unittest.main()
