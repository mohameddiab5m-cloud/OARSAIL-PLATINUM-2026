import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as security

class Stage244FinancialCorrectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/"stage244.sqlite"
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,"stage244_admin","مدير المرحلة 244","Stage244Pass#2026")
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage244_admin'").fetchone()[0]
            c.execute("INSERT INTO customers(customer_name) VALUES('عميل اختبار')")
            self.customer=c.execute("SELECT last_insert_rowid()").fetchone()[0]
            self.activity=c.execute("SELECT activity_id FROM activities WHERE activity_name='KAYAKING'").fetchone()[0]
            c.execute("INSERT INTO captains(captain_name) VALUES('كابتن أول'),('كابتن ثان')")
            self.captains=[r[0] for r in c.execute("SELECT captain_id FROM captains ORDER BY captain_id")]
        result=db.add_reception_revenue({"operation_date":"2026-11-01","customer_id":self.customer,
            "activity_id":self.activity,"participants":2,"total_amount":200,"operation_type":"Yacht Drive",
            "description":"تشغيل اختبار","cash_amount":200},self.user,self.path)
        self.revenue=result["revenue_id"]
        self.assignment=db.record_kayak_captain_rates(self.revenue,"Yacht Drive",2,[self.captains[0]],
            self.user,self.path)[0]["assignment_id"]
    def tearDown(self): self.tmp.cleanup()

    def test_revenue_date_yes_updates_linked_journals_in_place(self):
        with db.get_connection(self.path) as c:
            before=[tuple(r) for r in c.execute("SELECT journal_id,journal_date FROM journal_entries WHERE reference_id=? AND is_posted=1 ORDER BY journal_id",(self.revenue,))]
            lines_before={jid:[tuple(x) for x in c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=? ORDER BY line_id",(jid,))] for jid,_ in before}
        result=db.correct_revenue_date(self.revenue,"2026-10-31",None,"",self.user,True,self.path)
        self.assertFalse(result["reversal_journal_ids"])
        self.assertFalse(result["replacement_journal_ids"])
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT revenue_date FROM revenues WHERE revenue_id=?",(self.revenue,)).fetchone()[0],"2026-10-31")
            after=[tuple(r) for r in c.execute("SELECT journal_id,journal_date FROM journal_entries WHERE reference_id=? AND is_posted=1 ORDER BY journal_id",(self.revenue,))]
            self.assertEqual([x[0] for x in before],[x[0] for x in after])
            self.assertTrue(all(x[1]=="2026-10-31" for x in after))
            payment=c.execute("SELECT payment_id,payment_date FROM captain_payments WHERE revenue_id=? AND wage_type='KAYAK_DAILY'",(self.revenue,)).fetchone()
            self.assertEqual(payment["payment_date"],"2026-10-31")
            wage_journal=c.execute("SELECT journal_date FROM journal_entries WHERE transaction_type='KAYAK_WAGE_SETTLEMENT' AND reference_id=?",(payment["payment_id"],)).fetchone()
            self.assertEqual(wage_journal["journal_date"],"2026-10-31")
            for jid,_ in after:
                self.assertEqual(lines_before[jid],[tuple(x) for x in c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=? ORDER BY line_id",(jid,))])

    def test_revenue_date_no_keeps_posted_journal_unchanged(self):
        with db.get_connection(self.path) as c:
            before=[tuple(r) for r in c.execute("SELECT journal_id,journal_date,transaction_type FROM journal_entries WHERE reference_id=? ORDER BY journal_id",(self.revenue,))]
        result=db.correct_revenue_date(self.revenue,"2026-10-31","2026-11-25","تعديل تاريخ العملية دون القيد",self.user,False,self.path)
        self.assertFalse(result["journal_corrected"])
        with db.get_connection(self.path) as c:
            after=[tuple(r) for r in c.execute("SELECT journal_id,journal_date,transaction_type FROM journal_entries WHERE reference_id=? ORDER BY journal_id",(self.revenue,))]
            self.assertEqual(before,after)

    def test_captain_rate_correction_updates_the_immediate_payment_and_journal(self):
        with db.get_connection(self.path) as c:
            payment=c.execute("SELECT payment_id,amount,captain_id FROM captain_payments WHERE revenue_id=? AND wage_type='KAYAK_DAILY'",(self.revenue,)).fetchone()
            self.assertIsNotNone(payment)
            journal=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='KAYAK_WAGE_SETTLEMENT' AND reference_id=?",(payment["payment_id"],)).fetchone()
            self.assertIsNotNone(journal)
        result=db.correct_kayak_captain_rate(self.assignment,self.captains[1],75,"2026-11-25","تصحيح ريت",self.user,True,self.path)
        self.assertTrue(result["journal_updated"])
        self.assertEqual(result["payment_id"],int(payment["payment_id"]))
        with db.get_connection(self.path) as c:
            row=c.execute("SELECT captain_id,rate,wage_journal_id FROM kayak_operation_captains WHERE assignment_id=?",(self.assignment,)).fetchone()
            paid=c.execute("SELECT captain_id,amount,payment_date FROM captain_payments WHERE payment_id=?",(payment["payment_id"],)).fetchone()
            lines=[tuple(r) for r in c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=? ORDER BY line_id",(result["journal_id"],))]
            self.assertEqual((row[0],row[1],row[2]),(self.captains[1],75,None))
            self.assertEqual((paid[0],paid[1],paid[2]),(self.captains[1],75,"2026-11-25"))
            self.assertEqual(lines,[("5101",75.0,0.0),("101",0.0,75.0)])
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='KAYAK_WAGE_ACCRUAL'").fetchone()[0],0)

    def test_captain_rate_correction_does_not_change_unrelated_rowing_cash_journal(self):
        # A separate rowing monthly settlement is not linked to this kayak operation.
        db.add_captain_payment({'payment_date':'2026-11-01','captain_id':self.captains[0],
            'wage_type':'ROWING_MONTHLY','amount':30,'payment_account_code':'101'},self.user,self.path)
        with db.get_connection(self.path) as c:
            rowing_before=tuple(c.execute("SELECT journal_id,journal_date,description FROM journal_entries WHERE transaction_type='ROWING_WAGE_SETTLEMENT'").fetchone())
            rowing_lines_before=[tuple(r) for r in c.execute("SELECT jl.account_code,jl.debit,jl.credit FROM journal_lines jl JOIN journal_entries j USING(journal_id) WHERE j.transaction_type='ROWING_WAGE_SETTLEMENT' ORDER BY jl.line_id")]
        db.correct_kayak_captain_rate(self.assignment,self.captains[1],80,"2026-11-25","",self.user,True,self.path)
        with db.get_connection(self.path) as c:
            rowing_after=tuple(c.execute("SELECT journal_id,journal_date,description FROM journal_entries WHERE transaction_type='ROWING_WAGE_SETTLEMENT'").fetchone())
            rowing_lines_after=[tuple(r) for r in c.execute("SELECT jl.account_code,jl.debit,jl.credit FROM journal_lines jl JOIN journal_entries j USING(journal_id) WHERE j.transaction_type='ROWING_WAGE_SETTLEMENT' ORDER BY jl.line_id")]
            self.assertEqual(rowing_before,rowing_after)
            self.assertEqual(rowing_lines_before,rowing_lines_after)

if __name__=="__main__": unittest.main()
