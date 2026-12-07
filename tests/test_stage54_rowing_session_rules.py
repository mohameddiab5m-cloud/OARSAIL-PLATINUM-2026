import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage54RowingRulesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'stage54.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO captains(captain_name,is_active) VALUES('مدرب اختبار',1)")
            self.captain=c.execute("SELECT captain_id FROM captains WHERE captain_name='مدرب اختبار'").fetchone()[0]
            self.boat=c.execute("SELECT boat_id FROM boats WHERE boat_name='Yolette 03'").fetchone()[0]
            c.execute("INSERT INTO customers(customer_name,phone) VALUES('عميل الاستقبال','01000000000')")
            self.customer=c.execute("SELECT customer_id FROM customers WHERE phone='01000000000'").fetchone()[0]
    def tearDown(self): self.tmp.cleanup()
    def session(self, names):
        return db.add_rowing_session({
            'session_date':'2026-11-15','start_time':'16:00','end_time':'17:00',
            'boat_id':self.boat,'captain_id':self.captain,'customer_id':self.customer,
            'participants':names
        },None,self.path)
    def test_one_trainee_rate_is_90_and_reception_customer_is_linked(self):
        sid=self.session(['عميل الاستقبال'])
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT participant_count,captain_rate FROM rowing_sessions WHERE rowing_session_id=?',(sid,)).fetchone()
            participant=c.execute('SELECT customer_id,participant_name FROM rowing_session_participants WHERE rowing_session_id=?',(sid,)).fetchone()
        self.assertEqual((row['participant_count'],row['captain_rate']),(1,90))
        self.assertEqual(participant['customer_id'],self.customer)
    def test_two_trainees_rate_is_90_once_per_session(self):
        sid=self.session(['عميل الاستقبال','متدرب ثان'])
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT captain_rate FROM rowing_sessions WHERE rowing_session_id=?',(sid,)).fetchone()
            wages=c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='ROWING_SESSION_WAGE' AND reference_id=?",(sid,)).fetchone()[0]
        self.assertEqual(row['captain_rate'],90)
        self.assertEqual(wages,0)  # session rate is operational only; expense posts on actual cash payment
    def test_four_trainees_allowed_and_rate_remains_100(self):
        sid=self.session(['أ','ب','ج','د'])
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT participant_count,captain_rate FROM rowing_sessions WHERE rowing_session_id=?',(sid,)).fetchone()
            count=c.execute('SELECT COUNT(*) FROM rowing_session_participants WHERE rowing_session_id=?',(sid,)).fetchone()[0]
        self.assertEqual((row['participant_count'],row['captain_rate'],count),(4,100,4))

if __name__=='__main__': unittest.main()
