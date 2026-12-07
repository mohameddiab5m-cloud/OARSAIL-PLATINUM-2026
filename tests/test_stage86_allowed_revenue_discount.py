import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class AllowedRevenueDiscountTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'t.sqlite'; db.initialize(self.path)
        import security_adapter as security
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'tester','مدير اختبار','TestPass#2026Strong')
            self.activity=c.execute("SELECT activity_id,revenue_account_code FROM activities WHERE activity_name='KAYAKING'").fetchone()
    def tearDown(self): self.tmp.cleanup()
    def test_discount_is_separate_contra_revenue_and_receipts_are_net(self):
        rid=db.add_revenue({'revenue_date':'2026-11-19','activity_id':self.activity['activity_id'],
            'description':'إيراد بخصم','customer_name':'عميل اختبار','total_amount':1000,'discount_amount':100,
            'cash_amount':900,'bank_amount':0,'vodafone_amount':0,'waffarha_amount':0,
            'revenue_account_code':self.activity['revenue_account_code']},1,self.path)
        with db.get_connection(self.path) as c:
            r=c.execute('SELECT total_amount,gross_amount,discount_amount FROM revenues WHERE revenue_id=?',(rid,)).fetchone()
            self.assertEqual((r['total_amount'],r['gross_amount'],r['discount_amount']),(900,1000,100))
            a=c.execute("SELECT SUM(l.debit) d,SUM(l.credit) cr FROM journal_lines l JOIN journal_entries j USING(journal_id) WHERE j.transaction_type='REVENUE' AND j.reference_id=?",(rid,)).fetchone()
            self.assertAlmostEqual(a['d'],1000,places=2); self.assertAlmostEqual(a['cr'],1000,places=2)
            disc=c.execute("SELECT SUM(l.debit) FROM journal_lines l JOIN journal_entries j USING(journal_id) WHERE j.transaction_type='REVENUE' AND j.reference_id=? AND l.account_code='412'",(rid,)).fetchone()[0]
            self.assertAlmostEqual(disc,100,places=2)
    def test_discount_cannot_exceed_gross(self):
        with self.assertRaises(ValueError):
            db.add_revenue({'revenue_date':'2026-11-19','activity_id':self.activity['activity_id'],'total_amount':100,
                'discount_amount':100,'cash_amount':0,'bank_amount':0,'vodafone_amount':0,'waffarha_amount':0,
                'revenue_account_code':self.activity['revenue_account_code']},1,self.path)
