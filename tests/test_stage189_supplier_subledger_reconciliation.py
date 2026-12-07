import sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class SupplierSubledgerReconciliationStage189Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage189.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('stage189','Stage 189','s','h','admin')")
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage189'").fetchone()[0]
        self.supplier=db.add_supplier({'supplier_name':'مورد اختبار المرحلة 189'},self.user,self.path)
    def tearDown(self): self.tmp.cleanup()
    def test_reports_linked_supplier_balance_from_posted_ledger(self):
        db.create_party_account({'party_type':'SUPPLIER','party_id':self.supplier,'party_name':'مورد اختبار المرحلة 189',
            'account_code':'22901','account_name':'مورد اختبار 189','account_type':'LIABILITY'},self.user,self.path)
        db.add_manual_journal({'journal_date':'2026-11-12','description':'فاتورة آجلة اختبارية',
            'account_1':'6200','debit_1':250,'credit_1':0,'account_2':'22901','debit_2':0,'credit_2':250},self.user,self.path)
        r=db.supplier_subledger_reconciliation('2026-11-01','2026-11-30',self.path)
        self.assertEqual((r['total'],r['matched'],r['mismatched']),(1,0,1))
        self.assertEqual(r['rows'][0]['credit_balance'],250)
        self.assertIn('رغم اعتماد السداد الكامل عند الشراء',r['rows'][0]['issues'])
    def test_flags_supplier_without_dedicated_subledger_account(self):
        r=db.supplier_subledger_reconciliation(path=self.path)
        self.assertEqual(r['mismatched'],1)
        self.assertIn('لا يوجد حساب أستاذ مساعد',r['rows'][0]['issues'])
    def test_flags_orphaned_supplier_party_account(self):
        db.create_party_account({'party_type':'SUPPLIER','party_name':'حساب مورد غير مربوط','account_code':'22902',
            'account_name':'مورد غير مربوط','account_type':'LIABILITY'},self.user,self.path)
        r=db.supplier_subledger_reconciliation(path=self.path)
        self.assertEqual(len(r['orphaned_party_accounts']),1)
    def test_rejects_invalid_dates(self):
        with self.assertRaises(ValueError): db.supplier_subledger_reconciliation('2026/11/01','2026-11-30',self.path)
        with self.assertRaises(ValueError): db.supplier_subledger_reconciliation('2026-12-01','2026-11-30',self.path)

if __name__=='__main__': unittest.main()
