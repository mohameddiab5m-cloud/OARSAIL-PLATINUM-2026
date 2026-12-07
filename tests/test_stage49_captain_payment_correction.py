import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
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
    def _create_kayak_operation_payment(self, operation_date='2026-11-10', rate=320):
        with db.get_connection(self.path) as c:
            kayak = c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()[0]
        revenue_id = db.add_revenue({
            'revenue_date': operation_date, 'operation_date': operation_date,
            'activity_id': kayak, 'description': 'تشغيل كاياك للاختبار',
            'customer_name': 'عميل اختبار', 'total_amount': 500, 'cash_amount': 500,
            'revenue_account_code': '402',
        }, 1, self.path)
        created = db.record_kayak_captain_rates(
            revenue_id, 'Kayaking Ride', 1, [self.captain], 1, self.path, rate_value=rate)
        return int(created[0]['payment_id']), int(revenue_id)

    def test_kayak_immediate_payment_corrected_atomically(self):
        pid, revenue_id = self._create_kayak_operation_payment(rate=320)
        result=db.correct_captain_payment(pid,{'notes':'مصَحح'},'2026-11-14','تصحيح ملاحظة سجل الأجر',1,self.path)
        with db.get_connection(self.path) as c:
            p=c.execute('SELECT * FROM captain_payments WHERE payment_id=?',(pid,)).fetchone()
            self.assertEqual((p['payment_date'],p['amount'],p['payment_account_code'],p['revenue_id']),('2026-11-10',320,'101',revenue_id))
            self.assertEqual(p['notes'],'مصَحح')
            self.assertIsNone(p['expense_id'])
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='KAYAK_WAGE_SETTLEMENT' AND reference_id=?",(pid,)).fetchone()[0],1)
            journals=c.execute("SELECT journal_id,journal_date FROM journal_entries WHERE transaction_type='KAYAK_WAGE_SETTLEMENT' AND reference_id=? ORDER BY journal_id",(pid,)).fetchall()
            jid=int(journals[0]['journal_id'])
            self.assertEqual(journals[0]['journal_date'],'2026-11-10')
            self.assertEqual(c.execute('SELECT COUNT(*) FROM journal_lines WHERE journal_id=?',(jid,)).fetchone()[0],2)
            lines=c.execute('SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=?',(jid,)).fetchall()
            self.assertEqual({x['account_code'] for x in lines},{'5101','101'})
            self.assertAlmostEqual(sum(float(x['debit']) for x in lines),sum(float(x['credit']) for x in lines),places=2)
        self.assertEqual(result['updated_journal_ids'],[jid])
        self.assertEqual(result['reversal_journal_ids'],[])
        self.assertEqual(result['replacement_journal_ids'],[])
        self.assertEqual(len(db.captain_payment_correction_history(pid,self.path)),1)

    def test_rowing_payment_corrected_as_full_cash_payment_independent_of_session_rate(self):
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO rowing_sessions(session_date,start_time,end_time,duration_minutes,boat_id,captain_id,participant_count,captain_rate,status) VALUES('2026-11-10','10:00','11:00',60,?,?,1,100,'COMPLETED')",(self.boat,self.captain))
        pid=db.add_captain_payment({'payment_date':'2026-11-30','captain_id':self.captain,'wage_type':'ROWING_MONTHLY','amount':100,'payment_account_code':'101','notes':''},1,self.path)
        result=db.correct_captain_payment(pid,{'amount':120,'payment_account_code':'101'},'2026-11-30','تصحيح صرف',1,self.path)
        with db.get_connection(self.path) as c:
            p=c.execute('SELECT * FROM captain_payments WHERE payment_id=?',(pid,)).fetchone(); self.assertEqual((p['amount'],p['payment_account_code']),(120,'101'))
            j=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='ROWING_WAGE_SETTLEMENT' AND reference_id=? ORDER BY journal_id DESC LIMIT 1",(pid,)).fetchone()[0]
            d,cr=c.execute('SELECT SUM(debit),SUM(credit) FROM journal_lines WHERE journal_id=?',(j,)).fetchone(); self.assertAlmostEqual(d,cr,places=2)
        self.assertEqual(len(result['updated_journal_ids']),1)
        self.assertEqual(result['reversal_journal_ids'],[])
        self.assertEqual(result['replacement_journal_ids'],[])
    def test_duplicate_and_closed_period_blocked(self):
        pid, _ = self._create_kayak_operation_payment(rate=320)
        db.correct_captain_payment(pid,{'notes':'تصحيح أول'},'2026-11-14','تصحيح',1,self.path)
        with self.assertRaisesRegex(ValueError,'سبق تصحيح'):
            db.correct_captain_payment(pid,{'notes':'تصحيح ثان'},'2026-11-14','مرة أخرى',1,self.path)
        with self.assertRaisesRegex(ValueError,'لا يوجد ريت كاياك غير مدفوع'):
            db.add_captain_payment({'payment_date':'2026-11-10','captain_id':self.captain,'wage_type':'KAYAK_DAILY','amount':100,'payment_account_code':'101'},1,self.path)
        pid2, _ = self._create_kayak_operation_payment(operation_date='2026-11-20', rate=180)
        db.close_accounting_period('2026-11-14','2026-11-30',1,'إغلاق',self.path)
        with self.assertRaisesRegex(ValueError,'فترة محاسبية مغلقة'):
            db.correct_captain_payment(pid2,{'notes':'محاولة داخل فترة مغلقة'},'2026-11-15','محاولة',1,self.path)

    def test_invalid_fields_and_unbalanced_source_are_blocked_without_changes(self):
        pid, _ = self._create_kayak_operation_payment(rate=320)
        with self.assertRaisesRegex(ValueError,'حقول تصحيح'):
            db.correct_captain_payment(pid,{'expense_account_code':'6001'},'2026-11-14','حقل ممنوع',1,self.path)
        with db.get_connection(self.path) as c:
            jid=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='KAYAK_WAGE_SETTLEMENT' AND reference_id=?",(pid,)).fetchone()[0]
            c.execute('DELETE FROM journal_lines WHERE journal_id=?',(jid,))
            c.execute('INSERT INTO journal_lines(journal_id,account_code,debit,credit) VALUES(?,?,?,?)',(jid,'5101',320,0))
        with self.assertRaisesRegex(ValueError,'غير متوازن'):
            db.correct_captain_payment(pid,{'notes':'محاولة بعد إفساد القيد'},'2026-11-14','قيد غير متوازن',1,self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT amount FROM captain_payments WHERE payment_id=?',(pid,)).fetchone()[0],320)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM captain_payment_corrections').fetchone()[0],0)

if __name__=='__main__': unittest.main()
