import sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class PaidOnPurchasePolicyStage190Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage190.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('stage190','Stage 190','s','h','admin')")
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage190'").fetchone()[0]
        self.supplier=db.add_supplier({'supplier_name':'مورد السداد الفوري'},self.user,self.path)
    def tearDown(self): self.tmp.cleanup()
    def expense_data(self, cash=90, bank=0):
        return {'expense_date':'2026-11-20','description':'شراء مسدد فورًا','amount':90,
            'invoice_amount':100,'discount_amount':10,'cash_amount':cash,'bank_amount':bank,
            'vodafone_amount':0,'other_bank_amount':0,'expense_account_code':'6200','supplier_id':self.supplier}
    def test_purchase_must_be_paid_in_full_at_entry(self):
        with self.assertRaisesRegex(ValueError,'وسائل السداد'):
            db.add_expense(self.expense_data(cash=60,bank=0),self.user,self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM expenses').fetchone()[0],0)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM journal_entries').fetchone()[0],0)
    def test_full_immediate_payment_posts_one_balanced_journal(self):
        eid=db.add_expense(self.expense_data(cash=40,bank=50),self.user,self.path)
        with db.get_connection(self.path) as c:
            journals=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='EXPENSE' AND reference_id=?",(eid,)).fetchall()
            self.assertEqual(len(journals),1)
            totals=c.execute('SELECT SUM(debit),SUM(credit) FROM journal_lines WHERE journal_id=?',(journals[0]['journal_id'],)).fetchone()
            self.assertEqual((round(totals[0],2),round(totals[1],2)),(100,100))
        r=db.supplier_expense_journal_reconciliation(supplier_id=self.supplier,path=self.path)
        self.assertEqual((r['matched'],r['mismatched'],r['paid_total']),(1,0,90))
    def test_supplier_subledger_flags_any_payable_activity(self):
        db.create_party_account({'party_type':'SUPPLIER','party_id':self.supplier,'party_name':'مورد السداد الفوري',
            'account_code':'22910','account_name':'مورد السداد الفوري','account_type':'LIABILITY'},self.user,self.path)
        db.add_manual_journal({'journal_date':'2026-11-20','description':'رصيد مورد غير مسموح',
            'account_1':'6200','debit_1':90,'credit_1':0,'account_2':'22910','debit_2':0,'credit_2':90},self.user,self.path)
        r=db.supplier_subledger_reconciliation(path=self.path)
        self.assertEqual((r['matched'],r['mismatched']),(0,1))
        self.assertIn('السداد الكامل عند الشراء',r['rows'][0]['issues'])

if __name__=='__main__': unittest.main()
