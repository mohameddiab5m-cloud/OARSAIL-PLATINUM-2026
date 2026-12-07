import sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage235KayakRowingDailyReports(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'daily.sqlite'; db.initialize(self.path)
        with db.get_connection(self.path) as c:
            self.activities={r['activity_name'].upper():r['activity_id'] for r in c.execute('SELECT activity_id,activity_name FROM activities')}
            c.execute("INSERT INTO captains(captain_name,is_active) VALUES('كابتن يومي',1)")
            self.captain=c.execute("SELECT captain_id FROM captains WHERE captain_name='كابتن يومي'").fetchone()[0]
            self.boat=c.execute("SELECT boat_id FROM boats LIMIT 1").fetchone()[0]
            c.execute("INSERT INTO customers(customer_name,phone) VALUES('متدرب يومي','01000000000')")
            self.customer=c.execute("SELECT customer_id FROM customers WHERE customer_name='متدرب يومي'").fetchone()[0]
        db.assign_customer_segment(self.customer,'ROWING',path=self.path)

    def tearDown(self): self.tmp.cleanup()

    def test_kayak_daily_report_uses_water_operation_date(self):
        aid=self.activities['KAYAKING']
        db.add_revenue({'revenue_date':'2026-11-10','operation_date':'2026-11-11','activity_id':aid,
            'description':'كاياك يوم 11','customer_name':'عميل','total_amount':300,'cash_amount':300},None,self.path)
        db.add_revenue({'revenue_date':'2026-11-11','operation_date':'2026-11-12','activity_id':aid,
            'description':'كاياك يوم 12','customer_name':'عميل','total_amount':450,'cash_amount':450},None,self.path)
        report=db.daily_activity_net_report('KAYAKING','2026-11-10','2026-11-12',self.path)
        self.assertEqual([x['date'] for x in report['days']],['2026-11-11','2026-11-12'])
        self.assertEqual([x['revenue'] for x in report['days']],[300,450])
        self.assertEqual(report['totals']['revenue'],750)

    def test_rowing_daily_report_combines_subscription_receipts_and_attended_sessions_by_day(self):
        with db.get_connection(self.path) as c:
            plan=c.execute('SELECT plan_id FROM subscription_plans LIMIT 1').fetchone()[0]
        db.add_subscription({'sale_date':'2026-11-15','plan_id':plan,'customer_name':'متدرب يومي',
            'customer_id':self.customer,'amount':500,'payment_method':'Cash','expiry_date':'2026-12-31'},None,self.path)
        participants=[{'customer_id':self.customer,'participant_name':'متدرب يومي','attendance_status':'PRESENT'}]
        db.add_rowing_session({'session_date':'2026-11-15','start_time':'16:00','end_time':'17:00',
            'boat_id':self.boat,'captain_id':self.captain,'participants':participants},None,self.path)
        report=db.daily_activity_net_report('ROWING','2026-11-15','2026-11-15',self.path)
        self.assertEqual(len(report['days']),1)
        self.assertEqual(report['days'][0]['revenue'],500)
        self.assertEqual(report['days'][0]['captain_wages'],0)
        self.assertEqual(report['days'][0]['net_revenue'],500)

    def test_all_daily_activity_reports_dispatch_to_daily_renderer(self):
        source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        dispatch=source[source.index('if selected_name in ('):source.index('date_from=parse_user_date(date_from_text')]
        for label in ('تقرير الكاياك اليومي','تقرير التجديف اليومي','تقرير اللنش اليومي','تقرير الإرغوميتر اليومي','تقرير SUP اليومي','تقرير اليوجا اليومي'):
            self.assertIn(label,dispatch)

if __name__=='__main__': unittest.main()
