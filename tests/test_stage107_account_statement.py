import sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class AccountStatementStage107Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'stage107.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO accounts(account_code,account_name,account_type) VALUES('T-ASSET','أصل اختبار','ASSET')")
            c.execute("INSERT INTO accounts(account_code,account_name,account_type) VALUES('T-LIAB','جهة اختبار','LIABILITY')")
            db.post_journal(c,'2026-11-01','TEST',1,'رصيد سابق', [('T-ASSET',100,0),('101',0,100)], None)
            db.post_journal(c,'2026-11-03','TEST',2,'حركة خلال الفترة', [('T-ASSET',50,0),('101',0,50)], None)
            db.post_journal(c,'2026-11-01','TEST',3,'إثبات التزام', [('6200',80,0),('T-LIAB',0,80)], None)
            db.post_journal(c,'2026-11-04','TEST',4,'سداد جزء من الالتزام', [('T-LIAB',30,0),('101',0,30)], None)
    def tearDown(self): self.tmp.cleanup()
    def test_asset_opening_and_running_debit_nature(self):
        r=db.account_statement_report('T-ASSET','2026-11-02','2026-11-05',self.path)
        self.assertEqual(r['normal_side'],'مدين')
        self.assertEqual(r['opening_balance'],100)
        self.assertEqual(r['total_debit'],50)
        self.assertEqual(r['closing_balance'],150)
        self.assertEqual(r['rows'][0]['running_balance'],150)
    def test_liability_credit_nature_and_repayment(self):
        r=db.account_statement_report('T-LIAB','2026-11-02','2026-11-05',self.path)
        self.assertEqual(r['normal_side'],'دائن')
        self.assertEqual(r['opening_balance'],80)
        self.assertEqual(r['total_debit'],30)
        self.assertEqual(r['closing_balance'],50)
        self.assertEqual(r['rows'][0]['running_balance'],50)
    def test_no_date_filter_does_not_double_count_opening(self):
        r=db.account_statement_report('T-ASSET',None,None,self.path)
        self.assertEqual(r['opening_balance'],0)
        self.assertEqual(r['closing_balance'],150)
        self.assertEqual(len(r['rows']),2)
    def test_ui_uses_period_filtered_statement_service(self):
        source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('db.account_statement_report(code,d1,d2)',source)
        self.assertIn('رصيد أول المدة',source)
        self.assertIn('إجمالي المدين',source)
        self.assertIn('تصدير Excel',source)
        self.assertIn('طباعة / PDF',source)

    def test_invalid_period_and_unknown_account_are_rejected(self):
        with self.assertRaises(ValueError): db.account_statement_report('T-ASSET','2026-11-05','2026-11-02',self.path)
        with self.assertRaises(ValueError): db.account_statement_report('MISSING',path=self.path)

if __name__=='__main__': unittest.main()
