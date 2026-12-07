import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage232RowingAttendanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage232.sqlite'; db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO captains(captain_name,is_active) VALUES('الكابتن المسؤول',1)")
            self.primary=c.execute("SELECT captain_id FROM captains WHERE captain_name='الكابتن المسؤول'").fetchone()[0]
            c.execute("INSERT INTO captains(captain_name,is_active) VALUES('الكابتن المرافق',1)")
            self.assistant=c.execute("SELECT captain_id FROM captains WHERE captain_name='الكابتن المرافق'").fetchone()[0]
            self.boat=c.execute("SELECT boat_id FROM boats WHERE boat_name='Yolette 03'").fetchone()[0]
            self.customers=[]
            for i in range(4):
                c.execute("INSERT INTO customers(customer_name,phone) VALUES(?,?)",(f'متدرب {i+1}',f'0100000000{i}'))
                self.customers.append(c.execute("SELECT last_insert_rowid()").fetchone()[0])
        for cid in self.customers: db.assign_customer_segment(cid,'ROWING',path=self.path)
    def tearDown(self): self.tmp.cleanup()
    def add(self,n,assistant=None):
        participants=[{'customer_id':cid,'participant_name':f'متدرب {i+1}','attendance_status':'PRESENT' if i<n else 'ABSENT'} for i,cid in enumerate(self.customers)]
        return db.add_rowing_session({'session_date':'2026-11-15','start_time':'16:00','end_time':'17:00','boat_id':self.boat,'captain_id':self.primary,'assistant_captain_id':assistant,'participants':participants},None,self.path)
    def test_rate_90_for_one_or_two_present_and_assistant_is_saved(self):
        sid=self.add(2,self.assistant)
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT participant_count,captain_rate,assistant_captain_id FROM rowing_sessions WHERE rowing_session_id=?',(sid,)).fetchone()
            present=c.execute("SELECT COUNT(*) FROM rowing_session_attendance WHERE attendance_status='PRESENT'").fetchone()[0]
            absent=c.execute("SELECT COUNT(*) FROM rowing_session_attendance WHERE attendance_status='ABSENT'").fetchone()[0]
        self.assertEqual((row['participant_count'],row['captain_rate'],row['assistant_captain_id']),(2,90,self.assistant))
        self.assertEqual((present,absent),(2,2))
    def test_rate_100_for_three_or_four_present(self):
        sid=self.add(3)
        with db.get_connection(self.path) as c: rate=c.execute('SELECT captain_rate FROM rowing_sessions WHERE rowing_session_id=?',(sid,)).fetchone()[0]
        self.assertEqual(rate,100)
    def test_only_present_subscribers_consume_sessions(self):
        with db.get_connection(self.path) as c:
            plan=c.execute('SELECT plan_id FROM subscription_plans WHERE sessions_count>=2 LIMIT 1').fetchone()[0]
        sale=db.add_subscription({'sale_date':'2026-11-01','plan_id':plan,'customer_name':'متدرب 1','customer_id':self.customers[0],'amount':500,'payment_method':'Cash','expiry_date':'2026-12-31'},None,self.path)
        participants=[{'customer_id':self.customers[0],'participant_name':'متدرب 1','subscription_sale_id':sale,'attendance_status':'ABSENT'}, {'customer_id':self.customers[1],'participant_name':'متدرب 2','attendance_status':'PRESENT'}]
        db.add_rowing_session({'session_date':'2026-11-15','start_time':'16:00','end_time':'17:00','boat_id':self.boat,'captain_id':self.primary,'participants':participants},None,self.path)
        with db.get_connection(self.path) as c: used=c.execute('SELECT sessions_used FROM subscription_sales WHERE sale_id=?',(sale,)).fetchone()[0]
        self.assertEqual(used,0)

if __name__=='__main__': unittest.main()
