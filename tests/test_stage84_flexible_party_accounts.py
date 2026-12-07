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

class FlexiblePartyAccountTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage84.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c: security.create_first_admin(c,'stage84_admin','مدير الاختبار','TestPass#2026Strong')
    def tearDown(self): self.tmp.cleanup()
    def test_transfer_can_settle_credit_normal_party_account_in_reverse(self):
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO accounts(account_code,account_name,account_type) VALUES('22001','مورد تجريبي','LIABILITY')")
        db.add_manual_journal({'journal_date':'2026-11-01','description':'إثبات مديونية مورد',
            'account_1':'6200','debit_1':1000,'credit_1':0,'account_2':'22001','debit_2':0,'credit_2':1000},1,self.path)
        tid=db.add_transfer({'transfer_date':'2026-11-02','from_account_code':'22001','to_account_code':'101',
            'amount':400,'description':'تحصيل من المورد'},1,self.path)
        with db.get_connection(self.path) as c:
            lines=c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=(SELECT journal_id FROM journal_entries WHERE transaction_type='TRANSFER' AND reference_id=?)",(tid,)).fetchall()
            self.assertEqual(round(sum(x['debit'] for x in lines),2),400)
            self.assertEqual(round(sum(x['credit'] for x in lines),2),400)
            self.assertTrue(any(x['account_code']=='22001' and x['debit']==400 for x in lines))
    def test_account_menu_has_generic_party_creation_and_statement(self):
        source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('إضافة حساب / عميل / جهة',source)
        self.assertIn('def show_account_statement',source)
        self.assertIn('التحويلات المالية',source)
        self.assertIn('SELECT * FROM accounts WHERE is_active=1 ORDER BY account_code',source)

if __name__=='__main__': unittest.main()
