import sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class SupplierInvoiceReconciliationStage109Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'stage109.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('stage109','Stage 109','00','00','admin')")
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage109'").fetchone()[0]
        self.supplier=db.add_supplier({'supplier_name':'مورد المرحلة 109'},self.user,self.path)
    def tearDown(self): self.tmp.cleanup()
    def add_invoice(self, amount=90, invoice=100, discount=10, date='2026-11-10'):
        return db.add_expense({'expense_date':date,'description':'فاتورة مورد','amount':amount,
            'invoice_amount':invoice,'discount_amount':discount,'cash_amount':amount,
            'bank_amount':0,'vodafone_amount':0,'other_bank_amount':0,
            'expense_account_code':'6200','supplier_id':self.supplier},self.user,self.path)
    def test_matching_supplier_invoice_and_journal(self):
        self.add_invoice()
        r=db.supplier_expense_journal_reconciliation('2026-11-01','2026-11-30',self.supplier,self.path)
        self.assertEqual((r['total'],r['matched'],r['mismatched']),(1,1,0))
        self.assertEqual((r['invoice_total'],r['discount_total'],r['net_total'],r['paid_total']),(100,10,90,90))
    def test_detects_missing_journal(self):
        eid=self.add_invoice()
        with db.get_connection(self.path) as c:
            c.execute("DELETE FROM journal_entries WHERE transaction_type='EXPENSE' AND reference_id=?",(eid,))
        r=db.supplier_expense_journal_reconciliation(supplier_id=self.supplier,path=self.path)
        self.assertEqual(r['mismatched'],1)
        self.assertIn('لا يوجد قيد مصروف مرتبط',r['rows'][0]['issues'])
    def test_detects_duplicate_journal(self):
        eid=self.add_invoice()
        with db.get_connection(self.path) as c:
            db.post_journal(c,'2026-11-10','EXPENSE',eid,'قيد مكرر',[('6200',100,0),('411',0,10),('101',0,90)])
        r=db.supplier_expense_journal_reconciliation(supplier_id=self.supplier,path=self.path)
        self.assertIn('أكثر من قيد مرتبط',r['rows'][0]['issues'])
    def test_detects_wrong_journal_amount(self):
        eid=self.add_invoice()
        with db.get_connection(self.path) as c:
            jid=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='EXPENSE' AND reference_id=?",(eid,)).fetchone()[0]
            c.execute("UPDATE journal_lines SET credit=89 WHERE journal_id=? AND account_code='101'",(jid,))
        r=db.supplier_expense_journal_reconciliation(supplier_id=self.supplier,path=self.path)
        self.assertEqual(r['mismatched'],1)
        self.assertIn('غير متوازن',r['rows'][0]['issues'])
    def test_period_and_supplier_filters(self):
        self.add_invoice(date='2026-11-10')
        self.add_invoice(date='2026-12-02')
        r=db.supplier_expense_journal_reconciliation('2026-11-01','2026-11-30',self.supplier,self.path)
        self.assertEqual(r['total'],1)
        with self.assertRaises(ValueError): db.supplier_expense_journal_reconciliation('2026-12-01','2026-11-01',self.supplier,self.path)
        with self.assertRaises(ValueError): db.supplier_expense_journal_reconciliation('2026/11/01','2026-11-30',self.supplier,self.path)
    def test_ui_has_supplier_reconciliation_action_and_exports(self):
        app=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('مطابقة فواتير المورد المحدد',app)
        self.assertIn('db.supplier_expense_journal_reconciliation',app)
        self.assertIn('authorize("reports","view")',app)
        self.assertIn('تصدير Excel',app)
        self.assertIn('طباعة / PDF',app)

if __name__=='__main__': unittest.main()
