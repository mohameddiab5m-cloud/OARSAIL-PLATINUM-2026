import sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as security

class Stage363ApprovedFormIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'stage363.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'stage363_admin','مدير المرحلة 363','Stage363Pass#2026Strong')
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage363_admin'").fetchone()[0]
            self.activity=c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()[0]
            c.executemany("INSERT INTO captains(captain_name) VALUES(?)",[(f'كابتن اختبار {i}',) for i in range(1,8)])
            self.captains=[int(r[0]) for r in c.execute("SELECT captain_id FROM captains ORDER BY captain_id")]
            c.execute("INSERT INTO customers(customer_name) VALUES('عميل Stage363')")
            self.customer=int(c.execute("SELECT last_insert_rowid()").fetchone()[0])
        self.revenue_ids=[]

    def tearDown(self):
        self.tmp.cleanup()

    def _revenue(self, amount=500):
        result=db.add_reception_revenue({
            'operation_date':'2026-11-20','customer_id':self.customer,'activity_id':self.activity,
            'participants':3,'total_amount':amount,'operation_type':'Kayaking Ride',
            'description':'Stage363 direct kayak','cash_amount':amount
        },self.user,self.path)
        self.revenue_ids.append(int(result['revenue_id']))
        return int(result['revenue_id'])

    def test_kayak_rate_is_paid_immediately_per_revenue_even_same_captain_same_day(self):
        first=self._revenue(500)
        second=self._revenue(450)
        a=db.record_kayak_captain_rates(first,'Kayaking Ride',3,[self.captains[0]],self.user,self.path,
            captain_rates={str(self.captains[0]):75},pay_immediately=True)
        b=db.record_kayak_captain_rates(second,'Kayaking Ride',3,[self.captains[0]],self.user,self.path,
            captain_rates={str(self.captains[0]):60},pay_immediately=True)
        self.assertEqual(a[0]['paid_immediately'],True)
        self.assertEqual(b[0]['paid_immediately'],True)
        with db.get_connection(self.path) as c:
            rows=c.execute("SELECT payment_id,revenue_id,amount,payment_account_code FROM captain_payments WHERE wage_type='KAYAK_DAILY' ORDER BY payment_id").fetchall()
            self.assertEqual([(int(x['revenue_id']),float(x['amount']),x['payment_account_code']) for x in rows],[(first,75.0,'101'),(second,60.0,'101')])
            for row in rows:
                j=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='KAYAK_WAGE_SETTLEMENT' AND reference_id=? AND is_posted=1",(row['payment_id'],)).fetchone()
                self.assertIsNotNone(j)
                totals=c.execute("SELECT SUM(debit),SUM(credit) FROM journal_lines WHERE journal_id=?",(j['journal_id'],)).fetchone()
                self.assertEqual(round(float(totals[0]),2),round(float(row['amount']),2))
                self.assertEqual(round(float(totals[1]),2),round(float(row['amount']),2))

    def test_editing_immediately_paid_rate_updates_original_payment_and_balanced_journal(self):
        rid=self._revenue()
        row=db.record_kayak_captain_rates(rid,'Kayaking Ride',3,[self.captains[0]],self.user,self.path,
            captain_rates={str(self.captains[0]):75},pay_immediately=True)[0]
        result=db.correct_kayak_captain_rate(row['assignment_id'],self.captains[1],110,'2026-11-20','تصحيح ريت تجريبي',self.user,path=self.path)
        self.assertTrue(result['journal_updated'])
        self.assertEqual(result['new_rate'],110)
        with db.get_connection(self.path) as c:
            payment=c.execute("SELECT captain_id,amount FROM captain_payments WHERE payment_id=?",(result['payment_id'],)).fetchone()
            self.assertEqual(int(payment['captain_id']),self.captains[1])
            self.assertEqual(float(payment['amount']),110)
            lines=c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=? ORDER BY line_id",(result['journal_id'],)).fetchall()
            self.assertEqual([(x['account_code'],float(x['debit']),float(x['credit'])) for x in lines],[('5101',110.0,0.0),('101',0.0,110.0)])

    def test_cancelling_one_revenue_preserves_already_paid_captain_payments(self):
        first=self._revenue(500)
        second=self._revenue(450)
        db.record_kayak_captain_rates(first,'Kayaking Ride',3,[self.captains[0]],self.user,self.path,
            captain_rates={str(self.captains[0]):75},pay_immediately=True)
        db.record_kayak_captain_rates(second,'Kayaking Ride',3,[self.captains[0]],self.user,self.path,
            captain_rates={str(self.captains[0]):60},pay_immediately=True)
        with db.get_connection(self.path) as c:
            payment_ids=[int(x[0]) for x in c.execute("SELECT payment_id FROM captain_payments WHERE revenue_id=? ORDER BY payment_id",(first,)).fetchall()]
            second_payment=int(c.execute("SELECT payment_id FROM captain_payments WHERE revenue_id=? ORDER BY payment_id DESC LIMIT 1",(second,)).fetchone()[0])
        first_payment=payment_ids[0]
        result=db.delete_financial_source('REVENUE',first,self.user,path=self.path)
        self.assertEqual(result['source_id'],first)
        with db.get_connection(self.path) as c:
            rows=c.execute("SELECT p.payment_id,p.amount,EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id) cancelled FROM captain_payments p WHERE p.wage_type='KAYAK_DAILY' ORDER BY p.payment_id").fetchall()
            self.assertEqual([(int(x['payment_id']),float(x['amount']),int(x['cancelled'])) for x in rows],[(int(first_payment),75.0,0),(int(second_payment),60.0,0)])

    def test_maximum_five_kayak_captains_plus_launch_and_reject_sixth(self):
        rid=self._revenue()
        names=self.captains[:5]
        rates={str(cid):float(50+i) for i,cid in enumerate(names)}
        rows=db.record_kayak_captain_rates(rid,'Kayaking Ride',3,names,self.user,self.path,
            captain_rates=rates,launch_captain_id=self.captains[5],launch_rate=125)
        self.assertEqual(len(rows),6)
        self.assertEqual([x['assignment_role'] for x in rows],['KAYAK']*5+['LANCH'])
        rid2=self._revenue()
        with self.assertRaisesRegex(ValueError,'خمسة كباتن'):
            db.record_kayak_captain_rates(rid2,'Kayaking Ride',3,self.captains[:6],self.user,self.path,
                captain_rates={str(cid):50 for cid in self.captains[:6]})

    def test_kayak_owner_month_settlement_can_be_paid_by_bank_transfer(self):
        with db.get_connection(self.path) as c:
            owner_row=c.execute("SELECT owner_id FROM kayak_owners WHERE owner_type='EXTERNAL' AND owner_name LIKE '%بوردز%' ORDER BY owner_id LIMIT 1").fetchone()
            self.assertIsNotNone(owner_row)
            owner=int(owner_row['owner_id'])
            boats=c.execute("SELECT kayak_boat_id FROM kayak_fleet_boats").fetchall()
            for boat in boats:
                c.execute("INSERT INTO kayak_boat_operations(kayak_boat_id,operation_date) VALUES(?,?)",(int(boat['kayak_boat_id']),'2026-11-10'))
            c.execute("INSERT INTO revenues(revenue_date,activity_id,description,total_amount,cash_amount,revenue_account_code) VALUES('2026-11-10',?,'إيراد كاياك Stage363',100000,100000,'402')",(self.activity,))
            c.execute("INSERT INTO expenses(expense_date,activity_id,description,amount,cash_amount,expense_account_code) VALUES('2026-11-11',?,'أجور كاياك Stage363',20000,20000,'5101')",(self.activity,))
        draft=db.create_kayak_owner_settlement(owner,'2026-11-01','2026-11-30',17,self.user,self.path)
        result=db.approve_and_pay_kayak_owner_settlement(draft['settlement_id'],'2026-11-30',self.user,path=self.path,payment_account_code='102')
        self.assertEqual(result['payment_account_code'],'102')
        with db.get_connection(self.path) as c:
            payment=c.execute("SELECT payment_account_code,journal_id FROM kayak_owner_payments WHERE settlement_id=?",(draft['settlement_id'],)).fetchone()
            self.assertEqual(payment['payment_account_code'],'102')
            lines=c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=? ORDER BY line_id",(payment['journal_id'],)).fetchall()
            self.assertIn('102',{x['account_code'] for x in lines})
            self.assertAlmostEqual(sum(float(x['debit']) for x in lines),sum(float(x['credit']) for x in lines),places=2)

    def test_expense_dictionary_has_thirteen_main_categories_and_linked_subcategories(self):
        taxonomy=db.list_expense_taxonomy(path=self.path,include_inactive=False)
        mains={int(x['main_category_id']):x['main_category_name'] for x in taxonomy}
        self.assertEqual(len(mains),13)
        self.assertTrue(all(x['sub_category_id'] is None or int(x['main_category_id']) in mains for x in taxonomy))
        self.assertGreaterEqual(len({int(x['sub_category_id']) for x in taxonomy if x['sub_category_id'] is not None}),68)

    def test_native_forms_have_edit_delete_and_approved_payment_behaviors(self):
        source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        kayak=source[source.index('    def open_kayak_captain_rate_dialog('):source.index('    def reception_rowing_menu(',source.index('    def open_kayak_captain_rate_dialog('))]
        self.assertIn('for idx in range(5):',kayak)
        self.assertIn('pay_immediately=True',kayak)
        direct=source[source.index('    def open_direct_activity_registration('):source.index('    def daily_operations_page(',source.index('    def open_direct_activity_registration('))]
        self.assertIn('تعديل المحدد',direct)
        self.assertIn('حذف العملية المحددة',direct)
        self.assertIn('correct_selected_revenue_financial_record("subscriptions" if is_rowing else "kayak_revenue")',direct)
        self.assertIn('self._financial_delete_permission_override = "subscriptions" if is_rowing else "kayak_revenue"',direct)
        self.assertIn('self.delete_selected_record("REVENUE")',direct)
        self.assertIn('بيع اشتراك شهري',direct)
        self.assertIn('متابعة استخدام الحصص',direct)
        self.assertIn('if code in ("KAYAKING", "ROWING", "ERGOMETER", "SUP", "YOGA", "LANCH", "BOAT_RENTAL", "GYM_RENT", "OTHER"):',source)
        self.assertIn('عمولة وفرها 10%',direct)
        self.assertIn('waffarha_commission_var.set',direct)
        self.assertIn('نماذج الإيرادات المباشرة',source)
        self.assertIn('كل الحقول ثابتة',source) if 'كل الحقول ثابتة' in source else self.assertIn('جميع الحقول ثابتة',source)
        expenses=source[source.index('    def add_expense('):source.index('    def show_transport_allowance_form(',source.index('    def add_expense('))]
        self.assertIn('main_category',expenses)
        self.assertIn('sub_category',expenses)
        settlement=source[source.index('    def open_kayak_owner_settlement_form('):source.index('    def show_kayak_owner_statement(',source.index('    def open_kayak_owner_settlement_form('))]
        self.assertIn('payment_account_code=payment_account_code',settlement)
        self.assertIn('"تعديل"',settlement)
        self.assertIn('"حذف"',settlement)

if __name__=='__main__':
    unittest.main()
