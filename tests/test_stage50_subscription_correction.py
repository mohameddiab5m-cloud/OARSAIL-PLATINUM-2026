import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class SubscriptionCorrectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'s50.sqlite'
        db.initialize(self.path)
        import security_adapter as security
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'stage50_admin','مدير المرحلة 50','Stage50Pass#2026')
            plan=c.execute('SELECT plan_id FROM subscription_plans ORDER BY plan_id LIMIT 1').fetchone()
            self.plan=plan['plan_id']
        self.sale=db.add_subscription({'sale_date':'2026-11-10','plan_id':self.plan,'customer_name':'عميل اختبار',
            'amount':500,'payment_method':'Cash','expiry_date':'2026-12-10'},1,self.path)
    def tearDown(self): self.tmp.cleanup()
    def test_subscription_source_and_journal_corrected_atomically(self):
        r=db.correct_subscription_sale(self.sale,{'sale_date':'2026-11-12','amount':600,'payment_method':'Bank',
            'payment_account_code':'102'},'2026-11-14','تصحيح بيانات الاشتراك',1,self.path)
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT * FROM subscription_sales WHERE sale_id=?',(self.sale,)).fetchone()
            self.assertEqual(row['amount'],600); self.assertEqual(row['payment_account_code'],'102')
            self.assertEqual(row['sale_date'],'2026-11-12')
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='SUBSCRIPTION' AND reference_id=?",(self.sale,)).fetchone()[0],1)
            original=c.execute("SELECT journal_date FROM journal_entries WHERE transaction_type='SUBSCRIPTION' AND reference_id=? ORDER BY journal_id LIMIT 1",(self.sale,)).fetchone()
            replacement=c.execute("SELECT journal_date FROM journal_entries WHERE transaction_type='SUBSCRIPTION' AND reference_id=? ORDER BY journal_id DESC LIMIT 1",(self.sale,)).fetchone()
            self.assertEqual(original['journal_date'],'2026-11-12')
            self.assertEqual(replacement['journal_date'],'2026-11-12')
            for jid in r['updated_journal_ids']:
                totals=c.execute('SELECT SUM(debit),SUM(credit) FROM journal_lines WHERE journal_id=?',(jid,)).fetchone()
                self.assertAlmostEqual(totals[0],totals[1],places=2)
        self.assertEqual(len(db.subscription_sale_correction_history(self.sale,self.path)),1)
        self.assertEqual(r['reversal_journal_ids'],[])
        self.assertEqual(r['replacement_journal_ids'],[])
        self.assertEqual(len(r['updated_journal_ids']),1)
    def test_duplicate_correction_blocked(self):
        changes={'amount':500,'payment_method':'Cash','payment_account_code':'101'}
        db.correct_subscription_sale(self.sale,changes,'2026-11-14','تصحيح',1,self.path)
        with self.assertRaisesRegex(ValueError,'سبق تصحيح'):
            db.correct_subscription_sale(self.sale,changes,'2026-11-14','تصحيح آخر',1,self.path)
    def test_wrong_method_account_rejected_without_change(self):
        with self.assertRaisesRegex(ValueError,'لا يطابق'):
            db.correct_subscription_sale(self.sale,{'payment_method':'Bank','payment_account_code':'101'},'2026-11-14','سبب',1,self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT amount FROM subscription_sales WHERE sale_id=?',(self.sale,)).fetchone()[0],500)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM journal_corrections').fetchone()[0],0)
    def test_cannot_reduce_below_refunds(self):
        db.add_refund({'refund_date':'2026-11-11','source_type':'SUBSCRIPTION','source_id':self.sale,'amount':200,
            'payment_account_code':'101','reason':'مردود اختبار'},1,self.path)
        with self.assertRaisesRegex(ValueError,'أقل من المردودات'):
            db.correct_subscription_sale(self.sale,{'amount':100},'2026-11-14','سبب',1,self.path)

if __name__=='__main__': unittest.main()
