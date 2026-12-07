import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage55RowingCustomerAttendanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'stage55.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO captains(captain_name,is_active) VALUES('مدرب 55',1)")
            self.captain=c.execute("SELECT captain_id FROM captains WHERE captain_name='مدرب 55'").fetchone()[0]
            self.boat=c.execute("SELECT boat_id FROM boats WHERE boat_name='Yolette 03'").fetchone()[0]
            self.plan=c.execute("SELECT plan_id FROM subscription_plans WHERE sessions_count>=2 ORDER BY plan_id LIMIT 1").fetchone()[0]
            c.execute("INSERT INTO customers(customer_name,phone) VALUES('عميل أول','01011111111')")
            self.customer1=c.execute("SELECT customer_id FROM customers WHERE phone='01011111111'").fetchone()[0]
            c.execute("INSERT INTO customers(customer_name,phone) VALUES('عميل ثان','01022222222')")
            self.customer2=c.execute("SELECT customer_id FROM customers WHERE phone='01022222222'").fetchone()[0]
        # Stage 131 policy: subscriptions may only be sold to customers explicitly
        # classified in the ROWING segment. Keep these attendance fixtures valid.
        db.assign_customer_segment(self.customer1,'ROWING',path=self.path)
        db.assign_customer_segment(self.customer2,'ROWING',path=self.path)
    def tearDown(self): self.tmp.cleanup()
    def sale(self, customer_id, name):
        return db.add_subscription({'sale_date':'2026-11-01','plan_id':self.plan,'customer_name':name,
            'customer_id':customer_id,'amount':500,'payment_method':'Cash','expiry_date':'2026-12-31'},None,self.path)
    def session(self, participants):
        return db.add_rowing_session({'session_date':'2026-11-15','start_time':'16:00','end_time':'17:00',
            'boat_id':self.boat,'captain_id':self.captain,'participants':participants},None,self.path)
    def test_each_customer_has_separate_attendance_and_subscription_is_consumed(self):
        sale1=self.sale(self.customer1,'عميل أول')
        sale2=self.sale(self.customer2,'عميل ثان')
        sid=self.session([
            {'customer_id':self.customer1,'participant_name':'عميل أول','subscription_sale_id':sale1},
            {'customer_id':self.customer2,'participant_name':'عميل ثان','subscription_sale_id':sale2},
        ])
        with db.get_connection(self.path) as c:
            rows=c.execute('''SELECT a.customer_id,a.subscription_sale_id,a.sessions_consumed,ss.sessions_used
                FROM rowing_session_participants p JOIN rowing_session_attendance a USING(participant_id)
                LEFT JOIN subscription_sales ss ON ss.sale_id=a.subscription_sale_id
                WHERE p.rowing_session_id=? ORDER BY a.customer_id''',(sid,)).fetchall()
            attendance=c.execute('SELECT COUNT(*) FROM subscription_attendance WHERE sale_id IN (?,?)',(sale1,sale2)).fetchone()[0]
        self.assertEqual(len(rows),2)
        self.assertEqual([(r['customer_id'],r['subscription_sale_id'],r['sessions_consumed'],r['sessions_used']) for r in rows],
                         [(self.customer1,sale1,1,1),(self.customer2,sale2,1,1)])
        self.assertEqual(attendance,2)
    def test_subscription_cannot_be_used_for_another_customer(self):
        sale1=self.sale(self.customer1,'عميل أول')
        with self.assertRaisesRegex(ValueError,'لا يخص العميل'):
            self.session([{'customer_id':self.customer2,'participant_name':'عميل ثان','subscription_sale_id':sale1}])
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM rowing_sessions').fetchone()[0],0)
            self.assertEqual(c.execute('SELECT sessions_used FROM subscription_sales WHERE sale_id=?',(sale1,)).fetchone()[0],0)
    def test_attendance_is_recorded_even_without_subscription(self):
        sid=self.session([{'customer_id':self.customer1,'participant_name':'عميل أول'}])
        with db.get_connection(self.path) as c:
            row=c.execute('''SELECT a.customer_id,a.subscription_sale_id,a.sessions_consumed
                FROM rowing_session_participants p JOIN rowing_session_attendance a USING(participant_id)
                WHERE p.rowing_session_id=?''',(sid,)).fetchone()
        self.assertEqual((row['customer_id'],row['subscription_sale_id'],row['sessions_consumed']),
                         (self.customer1,None,0))

if __name__=='__main__': unittest.main()
