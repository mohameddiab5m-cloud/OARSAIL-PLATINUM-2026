import sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class SupplierDiscountClassificationStage191Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage191.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('stage191','Stage 191','s','h','admin')")
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage191'").fetchone()[0]
        self.supplier=db.add_supplier({'supplier_name':'مورد خصم اختبار'},self.user,self.path)
    def tearDown(self): self.tmp.cleanup()
    def add(self, kind):
        return db.add_expense({'expense_date':'2026-11-23','description':'فاتورة بخصم','amount':950,
            'invoice_amount':1000,'discount_amount':50,'discount_kind':kind,'cash_amount':950,
            'bank_amount':0,'vodafone_amount':0,'other_bank_amount':0,
            'expense_account_code':'6200','supplier_id':self.supplier},self.user,self.path)
    def lines(self,eid):
        with db.get_connection(self.path) as c:
            return {r['account_code']:(round(r['debit'],2),round(r['credit'],2)) for r in c.execute(
                "SELECT l.account_code,SUM(l.debit) debit,SUM(l.credit) credit FROM journal_lines l JOIN journal_entries j USING(journal_id) WHERE j.transaction_type='EXPENSE' AND j.reference_id=? GROUP BY l.account_code",(eid,))}
    def test_invoice_discount_reduces_expense_cost(self):
        eid=self.add('INVOICE'); lines=self.lines(eid)
        self.assertEqual(lines,{'6200':(950.0,0.0),'101':(0.0,950.0)})
        r=db.supplier_expense_journal_reconciliation(supplier_id=self.supplier,path=self.path)
        self.assertEqual((r['matched'],r['mismatched']),(1,0))
    def test_earned_settlement_discount_is_separate_income(self):
        eid=self.add('EARNED'); lines=self.lines(eid)
        self.assertEqual(lines,{'6200':(1000.0,0.0),'411':(0.0,50.0),'101':(0.0,950.0)})
        r=db.supplier_expense_journal_reconciliation(supplier_id=self.supplier,path=self.path)
        self.assertEqual((r['matched'],r['mismatched']),(1,0))
    def test_invalid_discount_kind_rejected_without_records(self):
        with self.assertRaisesRegex(ValueError,'نوع الخصم'):
            self.add('UNKNOWN')
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM expenses').fetchone()[0],0)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM journal_entries').fetchone()[0],0)

if __name__=='__main__': unittest.main()
