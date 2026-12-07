import shutil, tempfile, unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage286AccountingIntakeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=str(Path(self.tmp.name)/'test.sqlite')
        shutil.copy2(ROOT/'seed'/'OarSailPro.sqlite',self.path)
        db.initialize(self.path)
    def tearDown(self): self.tmp.cleanup()

    def test_asset_purchase_posts_and_links_balanced_journal(self):
        result=db.register_fixed_asset({
            'asset_code':'AST-286','asset_name':'كاياك اختبار','quantity':2,
            'acquisition_date':'2026-11-01','acquisition_cost':30000,
            'residual_value':0,'useful_life_months':60,
            'asset_account_code':'1501','depreciation_account_code':'1591',
            'depreciation_expense_account_code':'5600','payment_account_code':'102',
            'posting_mode':'POST'},None,self.path)
        self.assertTrue(result['acquisition_posted'])
        with db.get_connection(self.path) as c:
            a=c.execute('SELECT acquisition_journal_id FROM fixed_assets WHERE asset_id=?',(result['asset_id'],)).fetchone()
            lines=c.execute('SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=? ORDER BY line_id',(result['journal_id'],)).fetchall()
            sums=c.execute('SELECT SUM(debit),SUM(credit) FROM journal_lines WHERE journal_id=?',(result['journal_id'],)).fetchone()
        self.assertEqual(a['acquisition_journal_id'],result['journal_id'])
        self.assertAlmostEqual(sums[0],sums[1],places=2)
        self.assertEqual([(r['account_code'],r['debit'],r['credit']) for r in lines],[('1501',30000.0,0.0),('102',0.0,30000.0)])

    def test_existing_asset_journal_can_be_linked_without_second_posting(self):
        with db.get_connection(self.path) as c:
            jid=db.post_journal(c,'2026-11-02','MANUAL_ASSET_TEST',None,'اقتناء سابق',[('1502',5000,0),('101',0,5000)],None)
            before=c.execute('SELECT COUNT(*) FROM journal_entries').fetchone()[0]
        r=db.register_fixed_asset({'asset_name':'لنش سابق','quantity':1,'acquisition_date':'2026-11-02',
            'acquisition_cost':5000,'useful_life_months':60,'asset_account_code':'1502',
            'depreciation_account_code':'1591','depreciation_expense_account_code':'5600',
            'posting_mode':'LINK','existing_journal_id':jid},None,self.path)
        with db.get_connection(self.path) as c:
            after=c.execute('SELECT COUNT(*) FROM journal_entries').fetchone()[0]
        self.assertFalse(r['acquisition_posted'])
        self.assertEqual(r['journal_id'],jid)
        self.assertEqual(after,before)

    def test_depreciation_cannot_post_for_unlinked_asset(self):
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO fixed_assets(asset_code,asset_name,quantity,acquisition_date,acquisition_cost,useful_life_months,asset_account_code,depreciation_account_code,depreciation_expense_account_code,residual_value,depreciation_start_date) VALUES('OLD-U','أصل قديم غير مربوط',1,'2026-01-01',12000,12,'1501','1591','5600',0,'2026-01-01')")
        report=db.fixed_asset_depreciation_report('2026-11-01','2026-11-30',self.path)
        self.assertEqual(report['total_net_book_value'],0)
        self.assertEqual(report['unlinked_asset_count'],1)
        result=db.post_fixed_asset_depreciation_period('2026-11-01','2026-11-30',None,self.path)
        self.assertEqual(result['posted'],[])
        self.assertIn('غير مربوط',result['skipped'][0]['reason'])

    def test_duplicate_bank_journal_match_is_rejected(self):
        with db.get_connection(self.path) as c:
            j1=db.post_journal(c,'2026-11-05','BANK_TEST',None,'إيداع 500',[('102',500,0),('402',0,500)],None)
            j2=db.post_journal(c,'2026-11-06','BANK_TEST',None,'إيداع آخر 500',[('102',500,0),('402',0,500)],None)
            c.execute("INSERT INTO bank_statement_lines(bank_account_code,statement_date,description,reference,signed_amount,import_hash) VALUES('102','2026-11-05','إيداع 1','A',500,'hash-286-a')")
            c.execute("INSERT INTO bank_statement_lines(bank_account_code,statement_date,description,reference,signed_amount,import_hash) VALUES('102','2026-11-06','إيداع 2','B',500,'hash-286-b')")
            s1=c.execute("SELECT statement_line_id FROM bank_statement_lines WHERE reference='A'").fetchone()[0]
            s2=c.execute("SELECT statement_line_id FROM bank_statement_lines WHERE reference='B'").fetchone()[0]
        db.match_bank_statement_line(s1,j1,self.path)
        with self.assertRaisesRegex(ValueError,'قيد اليومية مرتبط بحركة كشف بنك أخرى'):
            db.match_bank_statement_line(s2,j1,self.path)


    def test_asset_depreciation_final_period_absorbs_rounding_remainder(self):
        result=db.register_fixed_asset({
            'asset_code':'AST-ROUND','asset_name':'أصل اختبار التقريب','quantity':1,
            'acquisition_date':'2026-01-01','depreciation_start_date':'2026-01-01',
            'acquisition_cost':100,'residual_value':0,'useful_life_months':3,
            'asset_account_code':'1501','depreciation_account_code':'1591',
            'depreciation_expense_account_code':'5600','payment_account_code':'101',
            'posting_mode':'POST'},None,self.path)
        amounts=[]
        for month in ('01','02','03'):
            posted=db.post_fixed_asset_depreciation_period(
                f'2026-{month}-01', f'2026-{month}-28' if month=='02' else f'2026-{month}-31',
                None,self.path)
            self.assertEqual(len(posted['posted']),1)
            amounts.append(posted['posted'][0]['amount'])
        self.assertEqual(amounts,[33.33,33.33,33.34])
        with db.get_connection(self.path) as c:
            total=c.execute('SELECT SUM(depreciation_amount) FROM asset_depreciation_runs WHERE asset_id=?',(result['asset_id'],)).fetchone()[0]
        self.assertAlmostEqual(total,100.0,places=2)
        report=db.fixed_asset_depreciation_report('2026-01-01','2026-03-31',self.path)
        self.assertAlmostEqual(report['total_period_depreciation'],100.0,places=2)

    def test_depreciation_start_cannot_precede_acquisition(self):
        with self.assertRaisesRegex(ValueError,'لا يجوز أن يبدأ الإهلاك قبل تاريخ اقتناء الأصل'):
            db.register_fixed_asset({'asset_name':'أصل بتاريخ غير صحيح','quantity':1,
                'acquisition_date':'2026-02-01','depreciation_start_date':'2026-01-01',
                'acquisition_cost':1000,'useful_life_months':12,'asset_account_code':'1501',
                'depreciation_account_code':'1591','depreciation_expense_account_code':'5600',
                'payment_account_code':'101','posting_mode':'POST'},None,self.path)

    def test_vat_document_requires_posted_source_journal(self):
        with db.get_connection(self.path) as c:
            activity=c.execute('SELECT activity_id,revenue_account_code FROM activities WHERE is_active=1 LIMIT 1').fetchone()
            cur=c.execute("INSERT INTO revenues(revenue_date,activity_id,description,customer_name,total_amount,cash_amount,bank_amount,vodafone_amount,waffarha_amount,revenue_account_code) VALUES('2026-11-10',?,'مصدر غير مرحل','عميل اختبار',100,100,0,0,0,?)",(activity['activity_id'],activity['revenue_account_code']))
            rid=cur.lastrowid
        with self.assertRaisesRegex(ValueError,'قبل ترحيل العملية الأصلية'):
            db.register_vat_document({'source_type':'REVENUE','source_id':rid,
                'tax_date':'2026-11-10','taxable_amount':100,'tax_rate':14,'tax_amount':14,'total_amount':114},None,self.path)

    def test_vat_document_reclassifies_only_after_posted_source_journal(self):
        with db.get_connection(self.path) as c:
            activity=c.execute('SELECT activity_id,revenue_account_code FROM activities WHERE is_active=1 LIMIT 1').fetchone()
        rid=db.add_revenue({'revenue_date':'2026-11-11','activity_id':activity['activity_id'],
            'description':'إيراد تجريبي شامل الضريبة','customer_name':'عميل اختبار',
            'total_amount':114,'cash_amount':114,'bank_amount':0,'vodafone_amount':0,'waffarha_amount':0,
            'revenue_account_code':activity['revenue_account_code']},None,self.path)
        result=db.register_vat_document({'source_type':'REVENUE','source_id':rid,
            'tax_date':'2026-11-11','invoice_number':'VAT-286-1','taxable_amount':100,
            'tax_rate':14,'tax_amount':14,'total_amount':114},None,self.path)
        self.assertEqual(result['tax_type'],'OUTPUT')
        self.assertEqual(result['tax_amount'],14)
        with db.get_connection(self.path) as c:
            source_count=c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='REVENUE' AND reference_id=? AND is_posted=1",(rid,)).fetchone()[0]
            tax_entry=c.execute("SELECT is_posted FROM journal_entries WHERE journal_id=?",(result['journal_id'],)).fetchone()
            sums=c.execute('SELECT SUM(debit),SUM(credit) FROM journal_lines WHERE journal_id=?',(result['journal_id'],)).fetchone()
        self.assertEqual(source_count,1)
        self.assertEqual(tax_entry['is_posted'],1)
        self.assertAlmostEqual(sums[0],sums[1],places=2)

    def test_vat_form_uses_existing_transaction_selector_not_manual_id(self):
        source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        block=source.split('    def add_vat_document_ui(self):',1)[1].split('    def manage_customers(self):',1)[0]
        self.assertIn('العملية الأصلية المسجلة (إيراد أو مصروف)',block)
        self.assertIn('tax=round(taxable*rate/100,2)',block)
        self.assertNotIn('رقم الإيراد أو المصروف',block)

if __name__=='__main__': unittest.main()
