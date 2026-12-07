import sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage233RowingSubscriptionDateGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage233.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO customers(customer_name,phone) VALUES('متدرب اختبار','01012345678')")
            self.customer=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            c.execute("INSERT INTO captains(captain_name,is_active) VALUES('كابتن اختبار',1)")
            self.captain=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            self.boat=c.execute("SELECT boat_id FROM boats WHERE COALESCE(is_active,1)=1 LIMIT 1").fetchone()[0]
            self.plan=c.execute('SELECT plan_id FROM subscription_plans WHERE sessions_count>0 LIMIT 1').fetchone()[0]
        db.assign_customer_segment(self.customer,'ROWING',path=self.path)
        self.sale=db.add_subscription({'sale_date':'2026-11-20','plan_id':self.plan,'customer_name':'متدرب اختبار',
            'customer_id':self.customer,'amount':500,'payment_method':'Cash','expiry_date':'2026-12-31'},None,self.path)
    def tearDown(self): self.tmp.cleanup()
    def test_future_subscription_is_not_offered_for_earlier_session(self):
        rows=db.active_customer_rowing_subscriptions(self.customer,'2026-11-19',self.path)
        self.assertFalse(any(x['sale_id']==self.sale for x in rows))
    def test_future_subscription_cannot_be_consumed_by_earlier_attendance(self):
        with self.assertRaisesRegex(ValueError,'قبل تاريخ شرائه'):
            db.add_rowing_session({'session_date':'2026-11-19','start_time':'16:00','end_time':'17:00',
                'boat_id':self.boat,'captain_id':self.captain,'participants':[{'customer_id':self.customer,
                'participant_name':'متدرب اختبار','subscription_sale_id':self.sale,'attendance_status':'PRESENT'}]},None,self.path)
        with db.get_connection(self.path) as c:
            used=c.execute('SELECT sessions_used FROM subscription_sales WHERE sale_id=?',(self.sale,)).fetchone()[0]
            sessions=c.execute('SELECT COUNT(*) FROM rowing_sessions').fetchone()[0]
        self.assertEqual(used,0); self.assertEqual(sessions,0)

if __name__=='__main__': unittest.main()
