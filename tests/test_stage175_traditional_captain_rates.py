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

class Stage175TraditionalCaptainRateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage175.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'stage175_admin','مدير المرحلة 175','Stage175Pass#2026Strong')
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage175_admin'").fetchone()[0]
            c.execute("INSERT INTO customers(customer_name,phone) VALUES('عميل تجريبي','01000000000')")
            self.customer=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            self.activity=c.execute("SELECT activity_id FROM activities WHERE activity_name='KAYAKING'").fetchone()[0]
            c.executemany('INSERT INTO captains(captain_name) VALUES(?)',[(f'كابتن {i}',) for i in range(1,9)])
            self.captains=[r[0] for r in c.execute('SELECT captain_id FROM captains ORDER BY captain_id')]
        result=db.add_reception_revenue({'operation_date':'2026-11-22','customer_id':self.customer,
            'activity_id':self.activity,'participants':8,'total_amount':1200,'operation_type':'Kayaking Ride',
            'description':'اختبار ريت يدوي','cash_amount':1200},self.user,self.path)
        self.revenue=result['revenue_id']
    def tearDown(self): self.tmp.cleanup()
    def test_five_manual_kayak_rates_plus_one_launch_captain(self):
        rates={self.captains[i]:float((i+1)*25) for i in range(5)}
        rows=db.record_kayak_captain_rates(self.revenue,'Kayaking Ride',8,self.captains[:5],self.user,self.path,
            captain_rates=rates,launch_captain_id=self.captains[5],launch_rate=175)
        self.assertEqual(len(rows),6)
        self.assertEqual(sum(r['rate'] for r in rows),550)
        self.assertEqual([r['assignment_role'] for r in rows],['KAYAK']*5+['LANCH'])
        with db.get_connection(self.path) as c:
            stored=c.execute('SELECT assignment_role,rate FROM kayak_operation_captains WHERE revenue_id=? ORDER BY assignment_id',(self.revenue,)).fetchall()
            self.assertEqual(len(stored),6)
            self.assertEqual(stored[-1]['assignment_role'],'LANCH')
            journal=c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='KAYAK_WAGE_ACCRUAL' AND reference_id=?",(self.revenue,)).fetchone()[0]
            self.assertEqual(journal,0)
    def test_manually_typed_full_captain_name_is_created_as_operational_rate(self):
        rows=db.record_kayak_captain_rates(self.revenue,'Kayaking Ride',3,['أحمد محمد عبدالسلام'],self.user,self.path,
            captain_rates={'أحمد محمد عبدالسلام':125})
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['captain_name'],'أحمد محمد عبدالسلام')
        with db.get_connection(self.path) as c:
            captain=c.execute("SELECT captain_id,is_active FROM captains WHERE captain_name=?",('أحمد محمد عبدالسلام',)).fetchone()
            self.assertIsNotNone(captain)
            assignment=c.execute("SELECT captain_id,rate FROM kayak_operation_captains WHERE revenue_id=?",(self.revenue,)).fetchone()
            self.assertEqual(assignment['captain_id'],captain['captain_id'])
            self.assertEqual(assignment['rate'],125)
            journal=c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='KAYAK_WAGE_ACCRUAL' AND reference_id=?",(self.revenue,)).fetchone()[0]
            self.assertEqual(journal,0)
    def test_manual_rate_requires_each_selected_captain_amount(self):
        with self.assertRaisesRegex(ValueError,'ريت يدوي'):
            db.record_kayak_captain_rates(self.revenue,'Kayaking Ride',2,[self.captains[0]],self.user,self.path,
                captain_rates={},launch_captain_id=None)
    def test_manual_rate_rejects_duplicate_launch_captain(self):
        with self.assertRaisesRegex(ValueError,'مختلفًا'):
            db.record_kayak_captain_rates(self.revenue,'Kayaking Ride',2,[self.captains[0]],self.user,self.path,
                captain_rates={self.captains[0]:90},launch_captain_id=self.captains[0],launch_rate=120)
    def test_manual_rate_rejects_seventh_regular_captain(self):
        with self.assertRaisesRegex(ValueError,'الحد الأقصى خمسة كباتن'):
            db.record_kayak_captain_rates(self.revenue,'Kayaking Ride',8,self.captains[:6],self.user,self.path,
                captain_rates={cid:90 for cid in self.captains[:6]})
    def test_existing_database_migration_preserves_old_assignments_as_kayak(self):
        with db.get_connection(self.path) as c:
            c.execute("ALTER TABLE kayak_operation_captains DROP COLUMN assignment_role")
            c.execute("INSERT INTO kayak_operation_captains(revenue_id,captain_id,operation_type,participants,rate,group_number) VALUES(?,?,?,?,?,?)",
                (self.revenue,self.captains[0],'Kayaking Ride',2,90,1))
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            row=c.execute("SELECT assignment_role,rate FROM kayak_operation_captains WHERE revenue_id=?",(self.revenue,)).fetchone()
            self.assertEqual(row['assignment_role'],'KAYAK')
            self.assertEqual(row['rate'],90)

    def test_ui_uses_five_manual_rows_and_separate_launch_row(self):
        source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        start=source.index('    def open_kayak_captain_rate_dialog(')
        end=source.index('\n    def reception_rowing_menu(',start)
        block=source[start:end]
        self.assertIn('for idx in range(5):',block)
        self.assertIn('كابتن اللنش',block)
        self.assertIn('captain_rates=rates',block)
        self.assertNotIn('tk.Checkbutton',block)
        self.assertNotIn('نسبة من إيراد العملية',block)
        self.assertIn('OARSAIL PLATINUM 2026',block)
        self.assertIn('إجمالي ريت الكباتن',block)
        self.assertIn('def reset_form():',block)
        self.assertIn('def print_form():',block)
        self.assertIn('text="حفظ ريت الكباتن"',block)
        self.assertIn('text="كابتن اللنش"',block)
        self.assertGreaterEqual(block.count('state="normal"'),2)
        self.assertIn('سيُضاف تلقائيًا لقائمة الكباتن',block)
        self.assertIn('pay_immediately=True',block)

if __name__=='__main__': unittest.main()
