import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as security

class Stage56KayakCaptainRateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage56.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'stage56_admin','مدير المرحلة 56','Stage56Pass#2026Strong')
            self.user_id=c.execute("SELECT user_id FROM users WHERE username='stage56_admin'").fetchone()[0]
            c.execute("INSERT INTO customers(customer_name,phone) VALUES('عميل كاياك','01011112222')")
            self.customer_id=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            self.activity=c.execute("SELECT activity_id FROM activities WHERE activity_name='KAYAKING'").fetchone()[0]
            c.execute("INSERT INTO captains(captain_name) VALUES('كابتن أول'),('كابتن ثان')")
            self.captains=[r[0] for r in c.execute('SELECT captain_id FROM captains ORDER BY captain_id DESC LIMIT 2')]
        result=db.add_reception_revenue({'operation_date':'2026-11-15','customer_id':self.customer_id,
            'activity_id':self.activity,'participants':5,'total_amount':500,'operation_type':'Yacht Drive',
            'description':'تشغيل كاياك','cash_amount':500},self.user_id,self.path)
        self.revenue_id=result['revenue_id']
    def tearDown(self): self.tmp.cleanup()
    def test_yacht_drive_rate_is_paid_immediately_per_captain(self):
        rows=db.record_kayak_captain_rates(self.revenue_id,'Yacht Drive',5,self.captains,self.user_id,self.path)
        self.assertEqual([r['rate'] for r in rows],[60,60])
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM kayak_operation_captains').fetchone()[0],2)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='KAYAK_WAGE_ACCRUAL'").fetchone()[0],0)
            self.assertTrue(all(r[0] is None for r in c.execute('SELECT wage_journal_id FROM kayak_operation_captains')))
            self.assertEqual(c.execute("SELECT COUNT(*) FROM expenses WHERE description='أجر كابتن كاياك'").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM captain_payments WHERE wage_type='KAYAK_DAILY'").fetchone()[0],2)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='KAYAK_WAGE_SETTLEMENT'").fetchone()[0],2)
    def test_bulk_day_shift_updates_rates_and_linked_cash_payment_dates(self):
        db.record_kayak_captain_rates(self.revenue_id,'Yacht Drive',5,self.captains,self.user_id,self.path)
        with db.get_connection(self.path) as c:
            before=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='KAYAK_WAGE_SETTLEMENT' AND reference_id IN (SELECT payment_id FROM captain_payments WHERE revenue_id=?)",(self.revenue_id,)).fetchall()
            before_ids={int(r['journal_id']) for r in before}
        result=db.shift_kayak_captain_rate_day('2026-11-15','2026-10-31',self.user_id,self.path)
        self.assertEqual(result['operations'],1)
        self.assertEqual(result['assignments'],2)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT revenue_date FROM revenues WHERE revenue_id=?",(self.revenue_id,)).fetchone()[0],'2026-11-15')
            self.assertEqual(c.execute("SELECT DISTINCT rate_date FROM kayak_operation_captains WHERE revenue_id=?",(self.revenue_id,)).fetchone()[0],'2026-10-31')
            after=c.execute("SELECT j.journal_id,j.journal_date,p.payment_date FROM captain_payments p JOIN journal_entries j ON j.transaction_type='KAYAK_WAGE_SETTLEMENT' AND j.reference_id=p.payment_id WHERE p.revenue_id=?",(self.revenue_id,)).fetchall()
            self.assertEqual(len(after),2)
            self.assertEqual({str(r['journal_date']) for r in after},{'2026-10-31'})
            self.assertEqual({str(r['payment_date']) for r in after},{'2026-10-31'})
            self.assertEqual({int(r['journal_id']) for r in after},before_ids)

    def test_kayaking_ride_always_90_per_captain(self):
        rows=db.record_kayak_captain_rates(self.revenue_id,'Kayaking Ride',2,[self.captains[0]],self.user_id,self.path)
        self.assertEqual(rows[0]['rate'],90)
    def test_kayaking_ride_rejects_more_than_five_captains(self):
        with db.get_connection(self.path) as c:
            c.executemany("INSERT INTO captains(captain_name) VALUES(?)", [(f"كابتن إضافي {i}",) for i in range(1,6)])
            extra=[r[0] for r in c.execute("SELECT captain_id FROM captains ORDER BY captain_id DESC LIMIT 5")]
        selected=self.captains+extra
        groups={cid:(i//2)+1 for i,cid in enumerate(selected)}
        with self.assertRaisesRegex(ValueError,"الحد الأقصى خمسة كباتن"):
            db.record_kayak_captain_rates(self.revenue_id,'Kayaking Ride',12,selected,self.user_id,
                self.path,captain_groups=groups)

    def test_yacht_drive_rate_brackets(self):
        for count,expected in ((1,30),(3,30),(4,60),(7,60),(8,90)):
            with self.subTest(count=count):
                # Each operation gets a separate revenue source.
                with db.get_connection(self.path) as c:
                    cur=c.execute("INSERT INTO reservations(reservation_date,customer_id,activity_id,participants,total_amount,status) VALUES('2026-11-15',?,?,?,100,'OPERATING')",(self.customer_id,self.activity,count))
                    reservation_id=cur.lastrowid
                    cur=c.execute("INSERT INTO revenues(revenue_date,activity_id,description,customer_name,total_amount,cash_amount,bank_amount,vodafone_amount,waffarha_amount,revenue_account_code,reservation_id) VALUES('2026-11-15',?,'اختبار شريحة','عميل كاياك',100,100,0,0,0,'402',?)",(self.activity,reservation_id))
                    revenue_id=cur.lastrowid
                result=db.record_kayak_captain_rates(revenue_id,'Yacht Drive',count,[self.captains[0]],self.user_id,self.path)
                self.assertEqual(result[0]['rate'],expected)

    def test_duplicate_accrual_is_blocked(self):
        db.record_kayak_captain_rates(self.revenue_id,'Yacht Drive',2,[self.captains[0]],self.user_id,self.path)
        with self.assertRaises(ValueError):
            db.record_kayak_captain_rates(self.revenue_id,'Yacht Drive',2,[self.captains[0]],self.user_id,self.path)
    def test_payment_receipt_is_created_with_rate_and_cannot_be_entered_twice(self):
        db.record_kayak_captain_rates(self.revenue_id,'Yacht Drive',2,[self.captains[0]],self.user_id,self.path)
        with self.assertRaisesRegex(ValueError,'يُصرف تلقائيًا'):
            db.add_captain_payment({'payment_date':'2026-11-15','captain_id':self.captains[0],
                'wage_type':'KAYAK_DAILY','amount':30,'payment_account_code':'101'},self.user_id,self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM expenses WHERE description='أجر كابتن كاياك'").fetchone()[0],0)
            settle=c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='KAYAK_WAGE_SETTLEMENT'").fetchone()[0]
            self.assertEqual(settle,1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM captain_payments WHERE wage_type='KAYAK_DAILY'").fetchone()[0],1)

if __name__=='__main__': unittest.main()
