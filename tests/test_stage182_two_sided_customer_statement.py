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

class Stage182TwoSidedCustomerStatementTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage182.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'stage182_admin','مدير الاختبار','Stage182Pass#2026Strong')
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage182_admin'").fetchone()[0]
            c.execute("INSERT INTO accounts(account_code,account_name,account_type) VALUES('6299','مصروف حصة ملاك الكاياك','EXPENSE')")
            c.execute("INSERT INTO accounts(account_code,account_name,account_type) VALUES('1029','بنك CIB اختبار','ASSET')")
        cid=db.add_customer({'customer_name':'Boards and boats sport'},self.path,self.user)
        self.party_id=db.create_party_account({'party_type':'CUSTOMER','party_id':cid,
            'party_name':'Boards and boats sport','account_code':'130182','account_name':'عميل استثنائي','account_type':'ASSET'},self.user,self.path)
        with db.get_connection(self.path) as c:
            r=c.execute("SELECT party_account_id,account_code FROM party_accounts WHERE party_account_id=?",(self.party_id,)).fetchone()
            self.code=r['account_code']
    def tearDown(self): self.tmp.cleanup()
    def test_customer_can_show_credit_balance_and_then_zero(self):
        db.record_party_transaction({'party_account_id':self.party_id,'transaction_date':'2026-11-20','transaction_kind':'PARTY_CREDIT','amount':2390,'offset_account_code':'6299','description':'حصة المالك'},self.user,self.path)
        report=db.account_statement_report(self.code,path=self.path)
        self.assertEqual(report['closing_side_actual'],'دائن')
        self.assertEqual(report['closing_balance_abs'],2390)
        self.assertEqual(report['rows'][-1]['running_side'],'دائن')
        db.record_party_transaction({'party_account_id':self.party_id,'transaction_date':'2026-11-22','transaction_kind':'PAYMENT','amount':2390,'offset_account_code':'1029','description':'سداد تجريبي'},self.user,self.path)
        report=db.account_statement_report(self.code,path=self.path)
        self.assertEqual(report['closing_side_actual'],'متزن')
        self.assertEqual(report['closing_balance_abs'],0)
    def test_customer_debit_balance_is_labeled_debit(self):
        db.record_party_transaction({'party_account_id':self.party_id,'transaction_date':'2026-11-20','transaction_kind':'CHARGE','amount':750,'offset_account_code':'6299','description':'مستحق على العميل'},self.user,self.path)
        report=db.account_statement_report(self.code,path=self.path)
        self.assertEqual(report['closing_side_actual'],'مدين')
        self.assertEqual(report['closing_balance_abs'],750)

if __name__=='__main__': unittest.main()
