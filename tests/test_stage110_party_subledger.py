import sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class PartySubledgerStage110Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage110.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('test110','اختبار','s','h','admin')")
            self.user=c.execute("SELECT user_id FROM users WHERE username='test110'").fetchone()[0]
    def tearDown(self): self.tmp.cleanup()
    def test_create_supplier_subledger_with_opening_and_period_movements(self):
        pid=db.create_party_account({'party_type':'SUPPLIER','party_name':'مورد اختبار','account_code':'22101',
            'account_name':'مورد اختبار - حساب مستقل','account_type':'LIABILITY','opening_balance':500,
            'opening_side':'دائن','offset_account_code':'204','opening_date':'2026-11-01'},self.user,self.path)
        db.add_manual_journal({'journal_date':'2026-11-05','description':'سداد جزئي للمورد',
            'account_1':'22101','debit_1':150,'credit_1':0,'account_2':'101','debit_2':0,'credit_2':150},self.user,self.path)
        report=db.party_account_balances_report('2026-11-03','2026-11-30','SUPPLIER',self.path)
        self.assertEqual(report['total_parties'],1)
        row=report['rows'][0]
        self.assertEqual(row['party_account_id'],pid)
        self.assertEqual(row['opening_balance'],500)
        self.assertEqual(row['period_debit'],150)
        self.assertEqual(row['closing_balance'],350)
        self.assertEqual(report['total_closing_credit_balance'],350)
        self.assertEqual(report['total_closing_debit_balance'],0)
    def test_customer_must_use_asset_account(self):
        with self.assertRaisesRegex(ValueError,'طبيعة الأصول'):
            db.create_party_account({'party_type':'CUSTOMER','party_name':'عميل','account_code':'13001',
                'account_type':'LIABILITY'},self.user,self.path)
    def test_duplicate_account_code_rejected(self):
        db.create_party_account({'party_type':'SUPPLIER','party_name':'مورد أ','account_code':'22102','account_type':'LIABILITY'},self.user,self.path)
        with self.assertRaisesRegex(ValueError,'مستخدم بالفعل'):
            db.create_party_account({'party_type':'SUPPLIER','party_name':'مورد ب','account_code':'22102','account_type':'LIABILITY'},self.user,self.path)
    def test_unbounded_report_does_not_double_count_opening(self):
        db.create_party_account({'party_type':'SUPPLIER','party_name':'مورد بلا فترة','account_code':'22103',
            'account_type':'LIABILITY'},self.user,self.path)
        db.add_manual_journal({'journal_date':'2026-11-05','description':'إثبات حركة',
            'account_1':'6200','debit_1':75,'credit_1':0,'account_2':'22103','debit_2':0,'credit_2':75},self.user,self.path)
        row=db.party_account_balances_report(path=self.path)['rows'][0]
        self.assertEqual(row['opening_balance'],0)
        self.assertEqual(row['closing_balance'],75)
    def test_mixed_party_closing_totals_are_split_by_actual_side(self):
        db.create_party_account({'party_type':'SUPPLIER','party_name':'مورد دائن','account_code':'22104','account_type':'LIABILITY'},self.user,self.path)
        db.create_party_account({'party_type':'CUSTOMER','party_name':'عميل مدين','account_code':'13104','account_type':'ASSET'},self.user,self.path)
        db.add_manual_journal({'journal_date':'2026-11-05','description':'إثبات رصيد مورد',
            'account_1':'6200','debit_1':250,'credit_1':0,'account_2':'22104','debit_2':0,'credit_2':250},self.user,self.path)
        db.add_manual_journal({'journal_date':'2026-11-05','description':'إثبات رصيد عميل',
            'account_1':'13104','debit_1':100,'credit_1':0,'account_2':'401','debit_2':0,'credit_2':100},self.user,self.path)
        report=db.party_account_balances_report(path=self.path)
        self.assertEqual(report['total_closing_credit_balance'],250)
        self.assertEqual(report['total_closing_debit_balance'],100)
    def test_report_rejects_invalid_period(self):
        with self.assertRaisesRegex(ValueError,'البداية'):
            db.party_account_balances_report('2026-11-30','2026-11-01',path=self.path)
    def test_menu_exposes_party_balance_report(self):
        source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('أرصدة الأطراف المستقلة',source)
        self.assertIn('def show_party_balances_report',source)
        self.assertIn('def manage_party_account',source)
        self.assertIn('تصدير Excel',source)

if __name__=='__main__': unittest.main()
