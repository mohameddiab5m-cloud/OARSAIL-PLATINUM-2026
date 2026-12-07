import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as security

class Stage81KayakRulesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage81.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'stage81_admin','مدير المرحلة 81','Stage81Pass#2026Strong')
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage81_admin'").fetchone()[0]
            c.execute("INSERT INTO customers(customer_name) VALUES('عميل اختبار')")
            self.customer=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            self.activity=c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()[0]
            c.execute("INSERT INTO captains(captain_name) VALUES('كابتن اختبار')")
            self.captain=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            c.execute("INSERT INTO revenues(revenue_date,activity_id,description,customer_name,total_amount,cash_amount,revenue_account_code) VALUES('2026-11-10',?,'كاياك','عميل اختبار',1000,1000,'402')",(self.activity,))
            self.revenue=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            c.execute("INSERT INTO expenses(expense_date,activity_id,description,amount,cash_amount,expense_account_code) VALUES('2026-11-11',?,'وقود كاياك',100,100,'6200')",(self.activity,))
        self.expense_id=1
    def tearDown(self): self.tmp.cleanup()
    def test_net_report_deducts_captain_wages_and_calculates_owner_share(self):
        db.record_kayak_captain_rates(self.revenue,'Yacht Drive',3,[self.captain],self.user,self.path)
        r=db.kayak_net_revenue_report('2026-11-01','2026-11-30',17,self.path)
        self.assertEqual(r['gross_revenue'],1000)
        self.assertEqual(r['operating_expenses'],100)
        # The operation rate is paid immediately and deducted exactly once.
        self.assertEqual(r['captain_wages_separate'],30)
        self.assertEqual(r['net_revenue'],870)
        self.assertEqual(r['owners_total_due'],147.9)
        self.assertFalse(r['captain_wages_excluded'])

    def test_kayak_wage_is_expensed_once_automatically_when_rate_is_recorded(self):
        db.record_kayak_captain_rates(self.revenue,'Yacht Drive',3,[self.captain],self.user,self.path)
        with self.assertRaisesRegex(ValueError,'يُصرف تلقائيًا'):
            db.add_captain_payment({
                'payment_date':'2026-11-10','captain_id':self.captain,
                'wage_type':'KAYAK_DAILY','amount':30,'payment_account_code':'101','notes':'محاولة صرف مكرر'
            },self.user,self.path)
        with db.get_connection(self.path) as c:
            payment_id=c.execute("SELECT payment_id FROM captain_payments WHERE revenue_id=? AND wage_type='KAYAK_DAILY'",(self.revenue,)).fetchone()[0]
            journal=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='KAYAK_WAGE_SETTLEMENT' AND reference_id=?",(payment_id,)).fetchone()
            lines=c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=? ORDER BY line_id",(journal['journal_id'],)).fetchall()
            self.assertEqual([(r['account_code'],r['debit'],r['credit']) for r in lines],[('5101',30.0,0.0),('101',0.0,30.0)])
        report=db.kayak_net_revenue_report('2026-11-01','2026-11-30',17,self.path)
        self.assertEqual(report['captain_wages_separate'],30)
        self.assertEqual(report['net_revenue'],870)

    def test_percentage_captain_rate_is_based_on_operation_revenue(self):
        rows=db.record_kayak_captain_rates(self.revenue,'Yacht Drive',3,[self.captain],self.user,self.path,rate_mode='PERCENT',rate_value=12.5)
        self.assertEqual(rows[0]['rate'],125)
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT rate_mode,rate_value,rate_base_amount FROM kayak_operation_captains').fetchone()
            self.assertEqual(tuple(row),('PERCENT',12.5,1000.0))

    def test_owner_share_is_calculated_per_kayak_only_when_linked_permit_exists(self):
        with db.get_connection(self.path) as c:
            reservation_id=c.execute("INSERT INTO reservations(reservation_date,activity_id,participants,total_amount,status) VALUES('2026-11-10',?,2,1000,'CONFIRMED')",(self.activity,)).lastrowid
            c.execute("INSERT INTO operation_permits(reservation_id,operation_date,participants,kayak_count,status) VALUES(?, '2026-11-10',2,4,'CLOSED')",(reservation_id,))
            c.execute("UPDATE revenues SET reservation_id=? WHERE revenue_id=?",(reservation_id,self.revenue))
        report=db.kayak_net_revenue_report('2026-11-01','2026-11-30',17,self.path)
        self.assertEqual(report['kayak_units'],4)
        self.assertEqual(report['gross_per_boat'],250)
        self.assertEqual(report['owner_share_per_boat'],38.25)
        self.assertEqual(report['owners_total_due'],153.0)

    def test_invalid_period_and_percent_are_rejected(self):
        with self.assertRaises(ValueError): db.kayak_net_revenue_report('2026-12-01','2026-11-01',17,self.path)
        with self.assertRaises(ValueError): db.record_kayak_captain_rates(self.revenue,'Yacht Drive',3,[self.captain],self.user,self.path,rate_mode='PERCENT',rate_value=120)

if __name__=='__main__': unittest.main()
