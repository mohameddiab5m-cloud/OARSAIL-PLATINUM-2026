import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class OperationalControlsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'ops.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO captains(captain_name,is_active) VALUES('كابتن اختبار',1)")
            c.execute("INSERT INTO reservations(reservation_date,participants,total_amount,status) VALUES('2026-11-14',3,0,'CONFIRMED')")
            self.captain=c.execute("SELECT captain_id FROM captains WHERE captain_name='كابتن اختبار'").fetchone()[0]
            self.reservation=c.execute("SELECT reservation_id FROM reservations ORDER BY reservation_id DESC LIMIT 1").fetchone()[0]
            self.boat=c.execute("SELECT boat_id FROM boats WHERE boat_name='Yolette 02'").fetchone()[0]
    def tearDown(self): self.tmp.cleanup()
    def rowing_data(self,start='16:00',end='17:00',boat=None,captain=None):
        return {'session_date':'2026-11-14','start_time':start,'end_time':end,'boat_id':boat or self.boat,
                'captain_id':captain or self.captain,'participants':['أ','ب','ج']}
    def test_overlapping_boat_session_is_rejected(self):
        db.add_rowing_session(self.rowing_data(),None,self.path)
        with self.assertRaisesRegex(ValueError,'تعارض في موعد المركب'):
            db.add_rowing_session(self.rowing_data('16:30','17:30'),None,self.path)
    def test_overlapping_captain_on_another_boat_is_rejected(self):
        db.add_rowing_session(self.rowing_data(),None,self.path)
        with db.get_connection(self.path) as c:
            other=c.execute("SELECT boat_id FROM boats WHERE boat_id<>? AND participant_capacity>=3 LIMIT 1",(self.boat,)).fetchone()[0]
        with self.assertRaisesRegex(ValueError,'تعارض في موعد الكابتن'):
            db.add_rowing_session(self.rowing_data('16:30','17:30',boat=other),None,self.path)
    def test_adjacent_sessions_are_allowed(self):
        db.add_rowing_session(self.rowing_data(),None,self.path)
        sid=db.add_rowing_session(self.rowing_data('17:00','18:00'),None,self.path)
        self.assertGreater(sid,0)
    def test_invalid_rowing_date_rejected(self):
        data=self.rowing_data(); data['session_date']='14-11-2026'
        with self.assertRaisesRegex(ValueError,'YYYY-MM-DD'):
            db.add_rowing_session(data,None,self.path)
    def test_permit_participant_count_must_match_reservation(self):
        with self.assertRaisesRegex(ValueError,'يجب أن يطابق عدد أفراد الحجز'):
            db.add_operation_permit({'reservation_id':self.reservation,'operation_date':'2026-11-14','participants':2,'kayak_count':2},None,self.path)
    def test_permit_requires_active_captain_when_selected(self):
        with db.get_connection(self.path) as c:
            c.execute("UPDATE captains SET is_active=0 WHERE captain_id=?",(self.captain,))
        with self.assertRaisesRegex(ValueError,'غير موجود أو غير نشط'):
            db.add_operation_permit({'reservation_id':self.reservation,'operation_date':'2026-11-14','participants':3,'kayak_count':3,'captain_id':self.captain},None,self.path)
    def test_permit_invalid_date_rejected(self):
        with self.assertRaisesRegex(ValueError,'YYYY-MM-DD'):
            db.add_operation_permit({'reservation_id':self.reservation,'operation_date':'14-11-2026','participants':3,'kayak_count':3},None,self.path)

if __name__=='__main__': unittest.main()
