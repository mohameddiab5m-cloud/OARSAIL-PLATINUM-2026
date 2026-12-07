import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class SourceFinancialCorrectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage47.sqlite'
        db.initialize(self.path)
        import security_adapter as security
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'stage47_admin','مدير المرحلة 47','Stage47Pass#2026')
            activity=c.execute("SELECT activity_id,revenue_account_code FROM activities WHERE activity_name='KAYAKING'").fetchone()
            category=c.execute("SELECT category_id,expense_account_code FROM expense_categories LIMIT 1").fetchone()
        self.activity=activity['activity_id']; self.rev_account=activity['revenue_account_code']
        self.revenue=db.add_revenue({'revenue_date':'2026-11-10','activity_id':self.activity,'description':'إيراد أصل',
            'total_amount':320,'cash_amount':200,'bank_amount':120,'vodafone_amount':0,'waffarha_amount':0,
            'revenue_account_code':self.rev_account},1,self.path)
        self.expense=db.add_expense({'expense_date':'2026-11-10','description':'مصروف أصل','amount':100,
            'cash_amount':60,'bank_amount':40,'vodafone_amount':0,'other_bank_amount':0,
            'expense_account_code':'6200'},1,self.path)
    def tearDown(self): self.tmp.cleanup()
    def test_revenue_source_and_journal_corrected_atomically(self):
        with db.get_connection(self.path) as c:
            original=c.execute("SELECT journal_id,journal_date,description FROM journal_entries WHERE transaction_type='REVENUE' AND reference_id=?",(self.revenue,)).fetchone()
            original_lines=[tuple(r) for r in c.execute('SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=? ORDER BY line_id',(original['journal_id'],))]
        result=db.correct_source_financial_record('REVENUE',self.revenue,
            {'total_amount':400,'cash_amount':300,'bank_amount':100,'revenue_date':'2026-11-12'},
            '2026-11-14','تصحيح إجمالي التحصيل',1,self.path)
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT * FROM revenues WHERE revenue_id=?',(self.revenue,)).fetchone()
            self.assertEqual(row['total_amount'],400); self.assertEqual(row['revenue_date'],'2026-11-12')
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='REVENUE' AND reference_id=?",(self.revenue,)).fetchone()[0],1)
            self.assertEqual(result['reversal_journal_ids'],[])
            self.assertEqual(result['replacement_journal_ids'],[])
            self.assertEqual(result['updated_journal_ids'],[int(original['journal_id'])])
            retained=c.execute('SELECT journal_date,description FROM journal_entries WHERE journal_id=?',(original['journal_id'],)).fetchone()
            self.assertEqual(retained['journal_date'],'2026-11-12')
            self.assertEqual(retained['description'],original['description'])
            retained_lines=[tuple(r) for r in c.execute('SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=? ORDER BY line_id',(original['journal_id'],))]
            self.assertNotEqual(retained_lines,original_lines)
            self.assertEqual(sum(x[1] for x in retained_lines),sum(x[2] for x in retained_lines))
            for jid in result['replacement_journal_ids']:
                totals=c.execute('SELECT SUM(debit),SUM(credit) FROM journal_lines WHERE journal_id=?',(jid,)).fetchone()
                self.assertAlmostEqual(totals[0],totals[1],places=2)
        self.assertEqual(len(db.source_financial_correction_history('REVENUE',self.revenue,self.path)),1)
    def test_legacy_original_date_before_system_start_can_be_corrected(self):
        # Simulate a legacy record entered with an incorrect year (2016).
        with db.get_connection(self.path) as c:
            c.execute('UPDATE revenues SET revenue_date=? WHERE revenue_id=?',('2016-06-11',self.revenue))
            c.execute("UPDATE journal_entries SET journal_date=? WHERE reference_id=? AND transaction_type='REVENUE'",('2016-06-11',self.revenue))
        result=db.correct_source_financial_record('REVENUE',self.revenue,
            {'revenue_date':'2026-06-11'},'2026-11-14','تصحيح سنة التاريخ',1,self.path)
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT revenue_date FROM revenues WHERE revenue_id=?',(self.revenue,)).fetchone()
            self.assertEqual(row['revenue_date'],'2026-06-11')
            self.assertEqual(result['reversal_journal_ids'],[])
            self.assertEqual(result['replacement_journal_ids'],[])
            self.assertEqual(len(result['updated_journal_ids']),1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='REVENUE' AND reference_id=?",(self.revenue,)).fetchone()[0],1)
            self.assertEqual(c.execute("SELECT journal_date FROM journal_entries WHERE journal_id=?",(result['updated_journal_ids'][0],)).fetchone()[0],'2026-06-11')

    def test_expense_source_and_journal_corrected(self):
        result=db.correct_source_financial_record('EXPENSE',self.expense,
            {'amount':150,'cash_amount':100,'bank_amount':50,'description':'مصروف مصحح'},
            '2026-11-14','تصحيح المصروف',1,self.path)
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT * FROM expenses WHERE expense_id=?',(self.expense,)).fetchone()
            self.assertEqual(row['amount'],150); self.assertEqual(row['description'],'مصروف مصحح')
            self.assertEqual(result['reversal_journal_ids'],[])
            self.assertEqual(result['replacement_journal_ids'],[])
            self.assertEqual(len(result['updated_journal_ids']),1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='EXPENSE' AND reference_id=?",(self.expense,)).fetchone()[0],1)
    def test_invalid_split_rolls_back_everything(self):
        with self.assertRaisesRegex(ValueError,'الإجمالي يجب'):
            db.correct_source_financial_record('REVENUE',self.revenue,
                {'total_amount':500,'cash_amount':100,'bank_amount':100},'2026-11-14','مبلغ غير متطابق',1,self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT total_amount FROM revenues WHERE revenue_id=?',(self.revenue,)).fetchone()[0],320)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM journal_corrections').fetchone()[0],0)
    def test_duplicate_source_correction_blocked(self):
        changes={'total_amount':320,'cash_amount':200,'bank_amount':120}
        db.correct_source_financial_record('REVENUE',self.revenue,changes,'2026-11-14','تصحيح أول',1,self.path)
        with self.assertRaisesRegex(ValueError,'سبق تصحيح'):
            db.correct_source_financial_record('REVENUE',self.revenue,changes,'2026-11-14','تصحيح ثان',1,self.path)
    def test_generic_date_edit_blocked_after_financial_correction(self):
        db.correct_source_financial_record('REVENUE',self.revenue,
            {'total_amount':320,'cash_amount':200,'bank_amount':120},'2026-11-14','تصحيح مالي',1,self.path)
        with self.assertRaisesRegex(ValueError,'خضع لتصحيح مالي'):
            db.edit_record('revenues',self.revenue,{'revenue_date':'2026-11-15'},1,'محاولة تعديل تاريخ',self.path)
    def test_closed_period_blocked(self):
        db.close_accounting_period('2026-11-01','2026-11-30',1,'إغلاق اختبار',self.path)
        with self.assertRaisesRegex(ValueError,'فترة محاسبية مغلقة'):
            db.correct_source_financial_record('EXPENSE',self.expense,
                {'amount':100,'cash_amount':60,'bank_amount':40},'2026-11-14','محاولة',1,self.path)
    def test_captain_linked_expense_and_other_source_types_blocked(self):
        with self.assertRaisesRegex(ValueError,'غير مدعوم'):
            db.correct_source_financial_record('CAPTAIN_PAYMENT',1,{'amount':10},'2026-11-14','سبب',1,self.path)
        with self.assertRaisesRegex(ValueError,'مصروف مرتبط بأجر كابتن'):
            with db.get_connection(self.path) as c:
                c.execute("INSERT INTO captains(captain_name) VALUES('كابتن اختبار')")
                captain_id=c.execute('SELECT captain_id FROM captains WHERE captain_name=?',('كابتن اختبار',)).fetchone()[0]
                c.execute("INSERT INTO captain_payments(payment_date,captain_id,wage_type,amount,expense_id) VALUES('2026-11-10',?,'KAYAK_DAILY',100,?)",(captain_id,self.expense))
            db.correct_source_financial_record('EXPENSE',self.expense,{'amount':100,'cash_amount':60,'bank_amount':40},'2026-11-14','محاولة',1,self.path)

if __name__=='__main__': unittest.main()

class ExactLegacyDateCorrectionRegressionTests(unittest.TestCase):
    def test_screenshot_case_2016_record_corrected_to_11_june_2026(self):
        tmp=tempfile.TemporaryDirectory(); path=Path(tmp.name)/'exact_legacy.sqlite'
        try:
            db.initialize(path)
            import security_adapter as security
            with db.get_connection(path) as c:
                security.create_first_admin(c,'legacy_admin','مدير','LegacyPass#2026')
                activity=c.execute("SELECT activity_id,revenue_account_code FROM activities WHERE activity_name='KAYAKING'").fetchone()
            rid=db.add_revenue({'revenue_date':'2026-11-10','activity_id':activity['activity_id'],
                'description':'إيراد يحتاج تصحيح السنة','total_amount':3610,'cash_amount':3610,
                'bank_amount':0,'vodafone_amount':0,'waffarha_amount':0,
                'revenue_account_code':activity['revenue_account_code']},1,path)
            with db.get_connection(path) as c:
                c.execute("UPDATE revenues SET revenue_date='2016-06-11' WHERE revenue_id=?",(rid,))
                c.execute("UPDATE journal_entries SET journal_date='2016-06-11' WHERE reference_id=? AND transaction_type='REVENUE'",(rid,))
            result=db.correct_source_financial_record('REVENUE',rid,{'revenue_date':'2026-06-11'},
                '2026-11-15','تصحيح سنة التاريخ كما في شاشة المستخدم',1,path)
            with db.get_connection(path) as c:
                self.assertEqual(c.execute('SELECT revenue_date FROM revenues WHERE revenue_id=?',(rid,)).fetchone()[0],'2026-06-11')
                self.assertEqual(result['reversal_journal_ids'],[])
                self.assertEqual(result['replacement_journal_ids'],[])
                self.assertEqual(len(result['updated_journal_ids']),1)
                self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='REVENUE' AND reference_id=?",(rid,)).fetchone()[0],1)
                for jid in result['updated_journal_ids']:
                    totals=c.execute('SELECT SUM(debit),SUM(credit) FROM journal_lines WHERE journal_id=?',(jid,)).fetchone()
                    self.assertAlmostEqual(totals[0],totals[1],places=2)
        finally:
            tmp.cleanup()

class Stage252FinancialCorrectionSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage252.sqlite'
        db.initialize(self.path)
        import security_adapter as security
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'stage252_admin','مدير المرحلة 252','Stage252Pass#2026')
            c.execute("INSERT INTO users(username,full_name,salt,password_hash,role,is_active) VALUES('operator252','مستخدم','x','x','operator',1)")
            self.operator=c.execute("SELECT user_id FROM users WHERE username='operator252'").fetchone()[0]
            activity=c.execute("SELECT activity_id,revenue_account_code FROM activities WHERE activity_name='KAYAKING'").fetchone()
        self.activity=activity['activity_id']; self.account=activity['revenue_account_code']
    def tearDown(self): self.tmp.cleanup()
    def test_financial_correction_rejects_non_admin(self):
        rid=db.add_revenue({'revenue_date':'2026-11-10','activity_id':self.activity,'description':'اختبار صلاحية',
            'total_amount':100,'cash_amount':100,'bank_amount':0,'vodafone_amount':0,'waffarha_amount':0,
            'revenue_account_code':self.account},1,self.path)
        with self.assertRaises(PermissionError):
            db.correct_source_financial_record('REVENUE',rid,{'description':'محاولة مستخدم'},'2026-11-14','',self.operator,self.path)
    def test_revenue_amount_correction_requires_reversing_dependent_waffarha_collections_first(self):
        rid=db.add_revenue({'revenue_date':'2026-11-10','activity_id':self.activity,'description':'إيراد مرتبط بتحصيل',
            'total_amount':1000,'cash_amount':0,'bank_amount':0,'vodafone_amount':0,'waffarha_amount':1000,
            'revenue_account_code':self.account},1,self.path)
        db.add_waffarha_collection({'collection_date':'2026-11-11','revenue_id':rid,'amount':300,
            'bank_account_code':'102'},1,self.path)
        with self.assertRaisesRegex(ValueError,'عكس التحصيلات والمردودات التابعة'):
            db.correct_source_financial_record('REVENUE',rid,{'total_amount':900,'waffarha_amount':900},
                '2026-11-14','تصحيح بعد التحصيل',1,self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT total_amount FROM revenues WHERE revenue_id=?',(rid,)).fetchone()[0],1000)

    def test_waffarha_correction_keeps_ten_percent_commission_balanced(self):
        rid=db.add_revenue({'revenue_date':'2026-11-10','activity_id':self.activity,'description':'وفرها',
            'total_amount':1000,'cash_amount':0,'bank_amount':0,'vodafone_amount':0,'waffarha_amount':1000,
            'revenue_account_code':self.account},1,self.path)
        result=db.correct_source_financial_record('REVENUE',rid,{'waffarha_amount':1200,'total_amount':1200},
            '2026-11-14','',1,self.path)
        with db.get_connection(self.path) as c:
            jid=result['updated_journal_ids'][0]
            lines={r['account_code']:(r['debit'],r['credit']) for r in c.execute('SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=?',(jid,))}
            self.assertEqual(lines['203'],(1080.0,0.0))
            self.assertEqual(lines['6201'],(120.0,0.0))
            self.assertEqual(lines['209'],(0.0,1200.0))
            self.assertEqual(c.execute('SELECT waffarha_commission_amount FROM revenues WHERE revenue_id=?',(rid,)).fetchone()[0],120.0)
    def test_discounted_revenue_correction_preserves_balanced_original_journal(self):
        rid=db.add_revenue({'revenue_date':'2026-11-10','activity_id':self.activity,'description':'خصم',
            'total_amount':100,'gross_amount':100,'discount_amount':10,'cash_amount':90,'bank_amount':0,
            'vodafone_amount':0,'waffarha_amount':0,'revenue_account_code':self.account},1,self.path)
        result=db.correct_source_financial_record('REVENUE',rid,{'total_amount':180,'gross_amount':200,
            'discount_amount':20,'cash_amount':180},'2026-11-14','',1,self.path)
        with db.get_connection(self.path) as c:
            jid=result['updated_journal_ids'][0]
            totals=c.execute('SELECT SUM(debit),SUM(credit) FROM journal_lines WHERE journal_id=?',(jid,)).fetchone()
            self.assertEqual((totals[0],totals[1]),(200.0,200.0))
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='REVENUE' AND reference_id=?",(rid,)).fetchone()[0],1)
