import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class AuditedEditingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'edit.sqlite'
        db.initialize(self.path)
    def tearDown(self): self.tmp.cleanup()
    def test_customer_edit_is_audited(self):
        cid=db.add_customer({'customer_name':'عميل قبل التعديل'},self.path)
        result=db.edit_record('customers',cid,{'customer_name':'عميل بعد التعديل'},7,'تصحيح الاسم',self.path)
        self.assertEqual(result['before']['customer_name'],'عميل قبل التعديل')
        self.assertEqual(db.audit_history('customers',cid,self.path)[0]['action'],'EDIT')
    def test_expense_date_edit_cannot_rewrite_posted_journal(self):
        with db.get_connection(self.path) as c:
            cur=c.execute("INSERT INTO expenses(expense_date,description,amount,cash_amount,expense_account_code) VALUES('2026-06-11','مصروف اختبار',10,10,'6200')")
            eid=cur.lastrowid
            jid=db.post_journal(c,'2026-06-11','EXPENSE',eid,'مصروف اختبار',[('6200',10,0),('101',0,10)])
        with self.assertRaisesRegex(ValueError,'قيد عكسي وإعادة ترحيل'):
            db.edit_record('expenses',eid,{'expense_date':'12/06/2026'},7,'تصحيح التاريخ',self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT expense_date FROM expenses WHERE expense_id=?',(eid,)).fetchone()[0],'2026-06-11')
            self.assertEqual(c.execute('SELECT journal_date FROM journal_entries WHERE journal_id=?',(jid,)).fetchone()[0],'2026-06-11')
    def test_financial_amount_edit_is_blocked(self):
        with self.assertRaisesRegex(ValueError,'لا يسمح بتعديل'):
            db.edit_record('expenses',1,{'amount':999},7,'تغيير مبلغ',self.path)
    def test_reason_is_not_required_and_audit_keeps_before_after(self):
        cid=db.add_customer({'customer_name':'اختبار'},self.path)
        db.edit_record('customers',cid,{'phone':'123'},7,'',self.path)
        history=db.audit_history('customers',cid,self.path)
        self.assertEqual(history[0]['action'],'EDIT')
        self.assertIn('phone',history[0]['details'])
    def test_invalid_date_is_rejected(self):
        with self.assertRaisesRegex(ValueError,'صيغة التاريخ'):
            db.edit_record('expenses',1,{'expense_date':'31/02/2026'},7,'تصحيح',self.path)

if __name__=='__main__': unittest.main()
