import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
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
    def tearDown(self): self.tmp.cleanup()

    def test_customer_and_kayak_captain_detail_by_period(self):
        db.add_subscription({'sale_date':'2026-06-12','plan_id':38,'customer_name':'عميل الفترة','amount':200,'payment_method':'Cash'},1,self.path)
        db.add_captain_payment({'payment_date':'2026-06-12','captain_id':self.captain,'wage_type':'KAYAK_DAILY','amount':150},1,self.path)
        result=db.reporting_details('2026-06-11','2026-06-30',self.path)
        self.assertEqual(result['customers'][0]['customer_name'],'عميل الفترة')
        self.assertEqual(result['customers'][0]['paid_amount'],200)
        self.assertEqual(result['kayak_captains'][0]['kayak_paid'],150)
        self.assertEqual(result['rowing_captains'],[])

    def test_outside_period_is_excluded(self):
        db.add_subscription({'sale_date':'2026-07-01','plan_id':38,'customer_name':'خارج الفترة','amount':200,'payment_method':'Cash'},1,self.path)
        result=db.reporting_details('2026-06-11','2026-06-30',self.path)
        self.assertEqual(result['customers'],[])

    def test_invalid_period_rejected(self):
        with self.assertRaises(ValueError):
            db.reporting_details('2026-07-01','2026-06-01',self.path)

if __name__=='__main__': unittest.main()
