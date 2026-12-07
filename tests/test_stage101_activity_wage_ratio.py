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

class Stage101ActivityWageRatioTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'stage101.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'stage101_admin','مدير المرحلة 101','Stage101Pass#2026Strong')
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage101_admin'").fetchone()[0]
            self.kayak=c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()[0]
            self.rowing=c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='ROWING'").fetchone()[0]
            self.captain=c.execute("INSERT INTO captains(captain_name) VALUES('كابتن اختبار')").lastrowid
    def tearDown(self):
        self.tmp.cleanup()

    def test_report_counts_kayak_rates_as_paid_immediately_and_once(self):
        kr=db.add_revenue({'revenue_date':'2026-11-05','activity_id':self.kayak,'total_amount':1000,
            'cash_amount':1000,'revenue_account_code':'402'},self.user,self.path)
        db.record_kayak_captain_rates(kr,'Yacht Drive',3,[self.captain],self.user,self.path)
        rr=db.add_revenue({'revenue_date':'2026-11-06','activity_id':self.rowing,'total_amount':500,
            'cash_amount':500,'revenue_account_code':'401'},self.user,self.path)
        # Operational session rates and old accrual-shaped journal entries are not cash wage payments.
        report=db.activity_wage_ratio_report('2026-11-01','2026-11-30',self.path)
        kayak,rowing=report['rows']
        self.assertEqual((kayak['income'],kayak['captain_wages'],kayak['net_after_wages']),(1000.0,30.0,970.0))
        self.assertEqual(kayak['wage_percent'],3.0)
        self.assertEqual((rowing['income'],rowing['captain_wages'],rowing['net_after_wages']),(500.0,0.0,500.0))
        self.assertEqual(rowing['wage_percent'],0.0)
        self.assertEqual(report['totals']['income'],1500.0)
        self.assertEqual(report['totals']['captain_wages'],30.0)
        self.assertEqual(report['totals']['net_after_wages'],1470.0)

    def test_rowing_subscription_sales_are_included_as_rowing_income(self):
        with db.get_connection(self.path) as c:
            plan=c.execute('SELECT plan_id FROM subscription_plans WHERE sessions_count>1 ORDER BY price,plan_id LIMIT 1').fetchone()[0]
        db.add_subscription({'sale_date':'2026-11-10','plan_id':plan,'customer_name':'متدرب','amount':700,'payment_method':'Cash'},self.user,self.path)
        report=db.activity_wage_ratio_report('2026-11-01','2026-11-30',self.path)
        self.assertEqual(report['rows'][1]['income'],700.0)
        self.assertEqual(report['rows'][1]['wage_percent'],0.0)

    def test_empty_income_has_zero_percent_and_reversed_period_is_rejected(self):
        report=db.activity_wage_ratio_report('2026-11-01','2026-11-30',self.path)
        self.assertEqual(report['totals']['wage_percent'],0.0)
        with self.assertRaises(ValueError):
            db.activity_wage_ratio_report('2026-11-30','2026-11-01',self.path)

    def test_ui_exposes_period_report_and_exports(self):
        source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('نسبة أجور الكباتن إلى الدخل',source)
        self.assertIn('activity_wage_ratio_report',source)
        self.assertIn('تصدير Excel',source)
        self.assertIn('طباعة / PDF',source)

if __name__=='__main__': unittest.main()
