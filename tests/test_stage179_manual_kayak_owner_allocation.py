import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as security

class Stage179ManualKayakAllocationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage179.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'stage179_admin','مدير المرحلة 179','Stage179Pass#2026Strong')
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage179_admin'").fetchone()[0]
            self.activity=c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()[0]
            c.execute("INSERT INTO revenues(revenue_date,activity_id,description,total_amount,cash_amount,bank_amount,revenue_account_code) VALUES('2026-11-10',?,'كاياك',15000,12000,3000,'402')",(self.activity,))
            self.revenue=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            c.execute("INSERT INTO expenses(expense_date,activity_id,description,amount,cash_amount,expense_account_code) VALUES('2026-11-11',?,'وقود',1000,1000,'6200')",(self.activity,))
    def tearDown(self): self.tmp.cleanup()
    def test_uses_total_revenue_and_user_entered_boats_and_days(self):
        r=db.kayak_net_revenue_report('2026-11-01','2026-11-30',17,self.path,operated_boats=10,operating_days=20)
        # All payment methods: 15,000 gross - 1,000 direct costs = 14,000; / (10 * 20) = 70 per boat/day.
        self.assertEqual(r['gross_revenue'],15000)
        self.assertEqual(r['net_revenue'],14000)
        self.assertEqual(r['boat_units_operated'],10)
        self.assertEqual(r['operating_days'],20)
        self.assertEqual(r['net_per_boat'],70)
        self.assertEqual(r['owner_share_per_boat'],11.9)
        self.assertEqual(r['owners_total_due'],2380)
    def test_more_than_seventeen_boats_is_rejected(self):
        with self.assertRaises(ValueError):
            db.kayak_net_revenue_report('2026-11-01','2026-11-30',17,self.path,operated_boats=18,operating_days=10)

if __name__=='__main__': unittest.main()
