import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as security

class Stage57BookingAndGroupTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage57.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'stage57_admin','مدير المرحلة 57','Stage57Pass#2026Strong')
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage57_admin'").fetchone()[0]
            c.execute("INSERT INTO customers(customer_name,phone) VALUES('عميل اختبار','01000000000')")
            self.customer=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            self.kayak=c.execute("SELECT activity_id FROM activities WHERE activity_name='KAYAKING'").fetchone()[0]
            self.rowing=c.execute("SELECT activity_id FROM activities WHERE activity_name='ROWING'").fetchone()[0]
            c.executemany('INSERT INTO captains(captain_name) VALUES(?)',[(f'كابتن {i}',) for i in range(1,8)])
            self.captains=[r[0] for r in c.execute('SELECT captain_id FROM captains ORDER BY captain_id')]
        rid=db.add_reservation({'reservation_date':'2026-11-20','reservation_time':'10:30','customer_id':None,
            'activity_id':self.kayak,'participants':12,'total_amount':0,'booking_type':'GROUP','group_name':'مجموعة النيل',
            'supervisor_name':'أحمد المشرف','contact_phone':'01012345678','booking_day':'Friday','status':'CONFIRMED'},self.user,self.path)
        self.reservation=rid
        result=db.add_reception_revenue({'operation_date':'2026-11-15','customer_id':self.customer,'activity_id':self.kayak,
            'participants':12,'total_amount':1200,'operation_type':'Kayaking Ride','description':'Kayaking Ride','cash_amount':1200},self.user,self.path)
        self.revenue=result['revenue_id']
    def tearDown(self): self.tmp.cleanup()
    def test_group_booking_fields_are_saved(self):
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT * FROM reservations WHERE reservation_id=?',(self.reservation,)).fetchone()
        self.assertEqual(row['booking_type'],'GROUP'); self.assertEqual(row['group_name'],'مجموعة النيل')
        self.assertEqual(row['supervisor_name'],'أحمد المشرف'); self.assertEqual(row['contact_phone'],'01012345678')
        self.assertEqual(row['reservation_time'],'10:30')
    def test_group_booking_requires_group_name(self):
        with self.assertRaises(ValueError):
            db.add_reservation({'reservation_date':'2026-11-20','participants':3,'booking_type':'GROUP'},self.user,self.path)
    def test_supervisor_requires_contact_phone(self):
        with self.assertRaises(ValueError):
            db.add_reservation({'reservation_date':'2026-11-20','participants':3,'booking_type':'INDIVIDUAL',
                'supervisor_name':'مشرف'},self.user,self.path)
    def test_kayaking_ride_supports_five_captains_by_group(self):
        chosen=self.captains[:5]; groups={chosen[i]:i//2+1 for i in range(5)}
        rows=db.record_kayak_captain_rates(self.revenue,'Kayaking Ride',12,chosen,self.user,self.path,captain_groups=groups)
        self.assertEqual(len(rows),5); self.assertEqual(sum(x['rate'] for x in rows),450)
        self.assertEqual([x['group_number'] for x in rows],[1,1,2,2,3])
    def test_kayaking_ride_rejects_six_captains(self):
        chosen=self.captains
        groups={cid:(i//2)+1 for i,cid in enumerate(chosen)}
        with self.assertRaisesRegex(ValueError,"الحد الأقصى خمسة كباتن"):
            db.record_kayak_captain_rates(self.revenue,'Kayaking Ride',12,chosen,self.user,self.path,captain_groups=groups)
    def test_legacy_reservation_schema_migrates_without_losing_rows(self):
        with db.get_connection(self.path) as c:
            c.execute('CREATE TABLE IF NOT EXISTS migration_probe(id INTEGER PRIMARY KEY, value TEXT)')
            c.execute("INSERT INTO migration_probe(value) VALUES('kept')")
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT value FROM migration_probe').fetchone()[0],'kept')
            self.assertIn('supervisor_name',{r[1] for r in c.execute('PRAGMA table_info(reservations)')})

if __name__=='__main__': unittest.main()
