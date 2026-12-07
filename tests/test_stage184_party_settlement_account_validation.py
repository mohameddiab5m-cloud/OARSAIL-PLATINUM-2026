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

class Stage184PartySettlementAccountValidationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage184.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'stage184_admin','مدير الاختبار','Stage184Pass#2026Strong')
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage184_admin'").fetchone()[0]
            c.execute("INSERT INTO accounts(account_code,account_name,account_type) VALUES('6299','مصروف حصة الملاك','EXPENSE')")
            c.execute("INSERT INTO accounts(account_code,account_name,account_type) VALUES('1029','بنك CIB اختبار','ASSET')")
        cid=db.add_customer({'customer_name':'Boards and boats sport'},self.path,self.user)
        self.party_id=db.create_party_account({'party_type':'CUSTOMER','party_id':cid,
            'party_name':'Boards and boats sport','account_code':'130184','account_name':'عميل استثنائي','account_type':'ASSET'},self.user,self.path)
        with db.get_connection(self.path) as c:
            r=c.execute("SELECT party_account_id,account_code FROM party_accounts WHERE party_account_id=?",(self.party_id,)).fetchone()
            self.party_code=r['account_code']
    def tearDown(self): self.tmp.cleanup()
    def test_payment_cannot_credit_expense_account(self):
        with self.assertRaisesRegex(ValueError,'خزينة أو بنك'):
            db.record_party_transaction({'party_account_id':self.party_id,'transaction_date':'2026-11-22','transaction_kind':'PAYMENT','amount':2390,'offset_account_code':'6299'},self.user,self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM journal_entries').fetchone()[0],0)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM party_transactions').fetchone()[0],0)
    def test_payment_posts_against_bank_asset(self):
        result=db.record_party_transaction({'party_account_id':self.party_id,'transaction_date':'2026-11-22','transaction_kind':'PAYMENT','amount':2390,'offset_account_code':'1029','description':'سداد حصة 17% عبر CIB'},self.user,self.path)
        with db.get_connection(self.path) as c:
            lines=c.execute('SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=? ORDER BY line_id',(result['journal_id'],)).fetchall()
        self.assertEqual([(r['account_code'],r['debit'],r['credit']) for r in lines],[(self.party_code,2390.0,0.0),('1029',0.0,2390.0)])
    def test_receipt_requires_asset_account(self):
        with self.assertRaisesRegex(ValueError,'خزينة أو بنك'):
            db.record_party_transaction({'party_account_id':self.party_id,'transaction_date':'2026-11-22','transaction_kind':'RECEIPT','amount':100,'offset_account_code':'6299'},self.user,self.path)

if __name__=='__main__': unittest.main()
