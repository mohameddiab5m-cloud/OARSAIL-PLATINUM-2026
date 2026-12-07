import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class ReportingDetailsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'reporting.sqlite'
        db.initialize(self.path)
        import security_adapter
        with db.get_connection(self.path) as c:
            security_adapter.create_first_admin(c,'report_admin','مدير التقارير','Strong#Pass2026')
            c.execute("INSERT INTO captains(captain_name) VALUES('كابتن التقرير')")
            self.captain=c.execute("SELECT captain_id FROM captains").fetchone()[0]
            self.kayak_activity=c.execute("SELECT activity_id,revenue_account_code FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()
            self.user=c.execute("SELECT user_id FROM users WHERE username='report_admin'").fetchone()[0]
    def tearDown(self): self.tmp.cleanup()

    def test_customer_and_kayak_captain_detail_by_period(self):
        db.add_subscription({'sale_date':'2026-06-12','plan_id':38,'customer_name':'عميل الفترة','amount':200,'payment_method':'Cash'},1,self.path)
        revenue_id=db.add_revenue({
            'revenue_date':'2026-06-12','operation_date':'2026-06-12',
            'activity_id':self.kayak_activity['activity_id'],'description':'تشغيل كاياك للتقرير',
            'customer_name':'عميل الكاياك','total_amount':500,'cash_amount':500,
            'bank_amount':0,'vodafone_amount':0,'waffarha_amount':0,
            'revenue_account_code':self.kayak_activity['revenue_account_code']
        },self.user,self.path)
        db.record_kayak_captain_rates(revenue_id,'Kayaking Ride',1,[self.captain],self.user,
                                      self.path,rate_value=150)
        result=db.reporting_details('2026-06-11','2026-06-30',self.path)
        self.assertEqual(result['customers'][0]['customer_name'],'عميل الفترة')
        self.assertEqual(result['customers'][0]['paid_amount'],200)
        kayak_row=next(x for x in result['kayak_captains'] if x['captain_id']==self.captain)
        self.assertEqual(kayak_row['kayak_paid'],150)
        self.assertEqual(kayak_row['kayak_operations'],1)
        self.assertEqual(kayak_row['kayak_payments'],1)
        self.assertEqual(result['rowing_captains'],[])

    def test_outside_period_is_excluded(self):
        db.add_subscription({'sale_date':'2026-07-01','plan_id':38,'customer_name':'خارج الفترة','amount':200,'payment_method':'Cash'},1,self.path)
        result=db.reporting_details('2026-06-11','2026-06-30',self.path)
        self.assertEqual(result['customers'],[])

    def test_invalid_period_rejected(self):
        with self.assertRaises(ValueError):
            db.reporting_details('2026-07-01','2026-06-01',self.path)

if __name__=='__main__': unittest.main()
