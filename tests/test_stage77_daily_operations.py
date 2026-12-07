import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage77DailyOperationsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage77.sqlite'
        db.initialize(self.path)
    def tearDown(self): self.tmp.cleanup()
    def test_open_rowing_day_and_idempotent_reopen_while_open(self):
        first=db.open_daily_operation('ROWING','2026-11-17',None,'فتح صباحي',self.path)
        second=db.open_daily_operation('ROWING','2026-11-17',None,'',self.path)
        self.assertEqual(first['operation_day_id'],second['operation_day_id'])
        self.assertEqual(second['status'],'OPEN')
    def test_kayak_and_rowing_days_are_separate(self):
        r=db.open_daily_operation('ROWING','2026-11-17',path=self.path)
        k=db.open_daily_operation('KAYAKING','2026-11-17',path=self.path)
        self.assertNotEqual(r['operation_day_id'],k['operation_day_id'])
        self.assertEqual(len(db.list_daily_operations(path=self.path)),2)
    def test_close_day_and_block_reopening_closed_day(self):
        row=db.open_daily_operation('KAYAKING','2026-11-17',path=self.path)
        closed=db.close_daily_operation(row['operation_day_id'],None,'انتهاء اليوم',self.path)
        self.assertEqual(closed['status'],'CLOSED')
        self.assertIsNotNone(closed['closed_at'])
        with self.assertRaisesRegex(ValueError,'تم إغلاق'):
            db.open_daily_operation('KAYAKING','2026-11-17',path=self.path)
    def test_kayak_close_blocked_when_permit_is_open(self):
        day=db.open_daily_operation('KAYAKING','2026-11-17',path=self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO reservations(reservation_date,participants,total_amount,status) VALUES('2026-11-17',2,100,'CONFIRMED')")
            rid=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            c.execute("INSERT INTO operation_permits(reservation_id,operation_date,participants,kayak_count,status) VALUES(?,'2026-11-17',2,1,'OPEN')",(rid,))
        with self.assertRaisesRegex(ValueError,'أذون تشغيل مفتوحة'):
            db.close_daily_operation(day['operation_day_id'],path=self.path)
    def test_invalid_activity_and_date_rejected(self):
        with self.assertRaises(ValueError): db.open_daily_operation('SUP','2026-11-17',path=self.path)
        with self.assertRaises(ValueError): db.open_daily_operation('ROWING','17-11-2026',path=self.path)

if __name__=='__main__': unittest.main()
