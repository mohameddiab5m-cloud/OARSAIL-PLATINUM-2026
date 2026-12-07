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

class Stage180CustomerAccountPolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage283_customer_policy.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'stage283_admin','مدير الاختبار','Stage283Pass#2026Strong')
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage283_admin'").fetchone()[0]
    def tearDown(self): self.tmp.cleanup()

    def test_new_kayak_customer_does_not_create_receivable_account(self):
        before_accounts=None
        with db.get_connection(self.path) as c:
            before_accounts=c.execute('SELECT COUNT(*) FROM accounts').fetchone()[0]
        cid=db.add_customer({'customer_name':'عميل كاياك نقدي','phone':'01000000000','segment_code':'KAYAK',
            'email':'accounts@example.test','address':'Cairo','tax_number':'123','notes':'تحصيل قبل الخدمة'},self.path,self.user)
        with db.get_connection(self.path) as c:
            party=c.execute("SELECT * FROM party_accounts WHERE party_type='CUSTOMER' AND party_id=?",(cid,)).fetchone()
            after_accounts=c.execute('SELECT COUNT(*) FROM accounts').fetchone()[0]
            self.assertIsNone(party)
            self.assertEqual(before_accounts,after_accounts)
            self.assertEqual(tuple(c.execute('SELECT address,tax_number FROM customers WHERE customer_id=?',(cid,)).fetchone()),('Cairo','123'))
            self.assertEqual(c.execute("SELECT segment_code FROM customer_segments WHERE customer_id=?",(cid,)).fetchone()[0],'KAYAK')

    def test_renaming_customer_does_not_create_a_ledger(self):
        cid=db.add_customer({'customer_name':'عميل بدون أجل'},self.path,self.user)
        db.update_customer_profile(cid,{'customer_name':'اسم معدل','manual_segments':[]},self.user,self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT customer_name FROM customers WHERE customer_id=?',(cid,)).fetchone()[0],'اسم معدل')
            self.assertEqual(c.execute("SELECT COUNT(*) FROM party_accounts WHERE party_type='CUSTOMER' AND party_id=?",(cid,)).fetchone()[0],0)

    def test_explicit_manual_customer_account_remains_supported_when_credit_is_approved(self):
        cid=db.add_customer({'customer_name':'عميل أجل استثنائي'},self.path,self.user)
        pid=db.create_party_account({'party_type':'CUSTOMER','party_id':cid,'party_name':'عميل أجل استثنائي',
            'account_code':'130001','account_name':'عميل أجل استثنائي - مدينون','account_type':'ASSET'},self.user,self.path)
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT party_name,account_code FROM party_accounts WHERE party_account_id=?',(pid,)).fetchone()
            self.assertEqual(tuple(row),('عميل أجل استثنائي','130001'))

if __name__=='__main__': unittest.main()
