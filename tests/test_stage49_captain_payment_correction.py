import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import database as db

class CaptainPaymentCorrectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage49.sqlite'; db.initialize(self.path)
        import security_adapter as security
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'stage49_admin','مدير المرحلة 49','Stage49Pass#2026')
            c.execute("INSERT INTO captains(captain_name) VALUES('كابتن اختبار')")
            self.captain=c.execute("SELECT captain_id FROM captains WHERE captain_name='كابتن اختبار'").fetchone()[0]
            c.execute("INSERT INTO boats(boat_code,boat_name,boat_type,participant_capacity,status,is_active) VALUES('T49','قارب اختبار','ROWING',4,'AVAILABLE',1)")
            self.boat=c.execute("SELECT boat_id FROM boats WHERE boat_code='T49'").fetchone()[0]
    def tearDown(self): self.tmp.cleanup()
    def test_kayak_payment_and_linked_expense_correct_atomically(self):
        pid=db.add_captain_payment({'payment_date':'2026-11-10','captain_id':self.captain,'wage_type':'KAYAK_DAILY','amount':320,'payment_account_code':'101','notes':'قديم'},1,self.path)
        result=db.correct_captain_payment(pid,{'payment_date':'2026-11-12','amount':350,'payment_account_code':'101','notes':'مصَحح'},'2026-11-14','تصحيح سجل الأجر',1,self.path)
        with db.get_connection(self.path) as c:
            p=c.execute('SELECT * FROM captain_payments WHERE payment_id=?',(pid,)).fetchone()
            e=c.execute('SELECT * FROM expenses WHERE expense_id=?',(p['expense_id'],)).fetchone()
            self.assertEqual((p['payment_date'],p['amount'],p['payment_account_code']),('2026-11-12',350,'101'))
            self.assertEqual((e['expense_date'],e['amount'],e['bank_amount'],e['cash_amount']),( '2026-11-12',350,0,350))
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='CAPTAIN_WAGE' AND reference_id=?",(pid,)).fetchone()[0],1)
            for jid in result['replacement_journal_ids']:
                d,cr=c.execute('SELECT SUM(debit),SUM(credit) FROM journal_lines WHERE journal_id=?',(jid,)).fetchone(); self.assertAlmostEqual(d,cr,places=2)
        self.assertEqual(len(db.captain_payment_correction_history(pid,self.path)),1)
    def test_rowing_payment_corrected_as_full_cash_payment_independent_of_session_rate(self):
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO rowing_sessions(session_date,start_time,end_time,duration_minutes,boat_id,captain_id,participant_count,captain_rate,status) VALUES('2026-11-10','10:00','11:00',60,?,?,1,100,'COMPLETED')",(self.boat,self.captain))
        pid=db.add_captain_payment({'payment_date':'2026-11-30','captain_id':self.captain,'wage_type':'ROWING_MONTHLY','amount':100,'payment_account_code':'101','notes':''},1,self.path)
        result=db.correct_captain_payment(pid,{'amount':120,'payment_account_code':'101'},'2026-11-14','تصحيح صرف',1,self.path)
        with db.get_connection(self.path) as c:
            p=c.execute('SELECT * FROM captain_payments WHERE payment_id=?',(pid,)).fetchone(); self.assertEqual((p['amount'],p['payment_account_code']),(120,'101'))
            j=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='ROWING_WAGE_SETTLEMENT' AND reference_id=? ORDER BY journal_id DESC LIMIT 1",(pid,)).fetchone()[0]
            d,cr=c.execute('SELECT SUM(debit),SUM(credit) FROM journal_lines WHERE journal_id=?',(j,)).fetchone(); self.assertAlmostEqual(d,cr,places=2)
        self.assertEqual(result['reversal_journal_ids'],[])
    def test_duplicate_and_closed_period_blocked(self):
        pid=db.add_captain_payment({'payment_date':'2026-11-10','captain_id':self.captain,'wage_type':'KAYAK_DAILY','amount':320,'payment_account_code':'101'},1,self.path)
        db.correct_captain_payment(pid,{'amount':300},'2026-11-14','تصحيح',1,self.path)
        with self.assertRaisesRegex(ValueError,'سبق تصحيح'):
            db.correct_captain_payment(pid,{'amount':280},'2026-11-14','مرة أخرى',1,self.path)
        with self.assertRaisesRegex(ValueError,'سبق صرف'):
            db.add_captain_payment({'payment_date':'2026-11-10','captain_id':self.captain,'wage_type':'KAYAK_DAILY','amount':100,'payment_account_code':'101'},1,self.path)
        db.close_accounting_period('2026-11-14','2026-11-30',1,'إغلاق',self.path)
        with self.assertRaisesRegex(ValueError,'فترة محاسبية مغلقة'):
            db.correct_captain_payment(pid,{'amount':90},'2026-11-15','محاولة',1,self.path)
    def test_invalid_fields_and_unbalanced_source_are_blocked_without_changes(self):
        pid=db.add_captain_payment({'payment_date':'2026-11-10','captain_id':self.captain,'wage_type':'KAYAK_DAILY','amount':320,'payment_account_code':'101'},1,self.path)
        with self.assertRaisesRegex(ValueError,'حقول تصحيح'):
            db.correct_captain_payment(pid,{'expense_account_code':'6001'},'2026-11-14','حقل ممنوع',1,self.path)
        with db.get_connection(self.path) as c:
            jid=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='CAPTAIN_WAGE' AND reference_id=?",(pid,)).fetchone()[0]
            c.execute('DELETE FROM journal_lines WHERE journal_id=?',(jid,)); c.execute('INSERT INTO journal_lines(journal_id,account_code,debit,credit) VALUES(?,?,?,?)',(jid,'5101',320,0))
        with self.assertRaisesRegex(ValueError,'غير متوازن'):
            db.correct_captain_payment(pid,{'amount':300},'2026-11-14','قيد غير متوازن',1,self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT amount FROM captain_payments WHERE payment_id=?',(pid,)).fetchone()[0],320)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM captain_payment_corrections').fetchone()[0],0)

if __name__=='__main__': unittest.main()
