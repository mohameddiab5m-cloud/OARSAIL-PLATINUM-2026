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

class Stage181PartyTransactionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage181.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'stage181_admin','مدير الاختبار','Stage181Pass#2026Strong')
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage181_admin'").fetchone()[0]
            c.execute("INSERT INTO accounts(account_code,account_name,account_type) VALUES('6299','مصروف حصة ملاك الكاياك','EXPENSE')")
            c.execute("INSERT INTO accounts(account_code,account_name,account_type) VALUES('1029','بنك CIB اختبار','ASSET')")
        self.customer_id=db.add_customer({'customer_name':'Boards and boats sport'},self.path,self.user)
        self.party_id=db.create_party_account({'party_type':'CUSTOMER','party_id':self.customer_id,
            'party_name':'Boards and boats sport','account_code':'130181','account_name':'عميل استثنائي','account_type':'ASSET'},self.user,self.path)
        with db.get_connection(self.path) as c:
            self.party=c.execute("SELECT party_account_id,account_code FROM party_accounts WHERE party_account_id=?",(self.party_id,)).fetchone()
            self.party_code=self.party['account_code']

    def tearDown(self): self.tmp.cleanup()

    def test_due_then_payment_posts_on_each_actual_transaction_date(self):
        due=db.record_party_transaction({'party_account_id':self.party_id,'transaction_date':'2026-11-20','transaction_kind':'PARTY_CREDIT','amount':2390,'offset_account_code':'6299','description':'حصة ملاك الكاياك 17%'},self.user,self.path)
        paid=db.record_party_transaction({'party_account_id':self.party_id,'transaction_date':'2026-11-22','transaction_kind':'PAYMENT','amount':2390,'offset_account_code':'1029','description':'سداد حصة ملاك الكاياك عبر CIB'},self.user,self.path)
        self.assertNotEqual(due['journal_id'],paid['journal_id'])
        with db.get_connection(self.path) as c:
            dates=[r[0] for r in c.execute('SELECT journal_date FROM journal_entries WHERE journal_id IN (?,?) ORDER BY journal_date',(due['journal_id'],paid['journal_id']))]
            self.assertEqual(dates,['2026-11-20','2026-11-22'])
            sums=c.execute('SELECT ROUND(SUM(debit),2),ROUND(SUM(credit),2) FROM journal_lines WHERE account_code=?',(self.party_code,)).fetchone()
            self.assertEqual(tuple(sums),(2390.0,2390.0))
            self.assertEqual(c.execute('SELECT COUNT(*) FROM party_transactions').fetchone()[0],2)
        report=db.party_transactions_report(self.party_id,path=self.path)
        self.assertEqual(len(report['rows']),2)
        self.assertEqual(report['statement']['closing_balance'],0)

    def test_invalid_or_zero_amount_does_not_post(self):
        with self.assertRaises(ValueError):
            db.record_party_transaction({'party_account_id':self.party_id,'transaction_date':'2026-11-22','transaction_kind':'PAYMENT','amount':0,'offset_account_code':'1029'},self.user,self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM journal_entries').fetchone()[0],0)

if __name__=='__main__': unittest.main()
