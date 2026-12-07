import sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage322RowingMonthlyPayrollTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/"stage322.sqlite"
        db.initialize(self.path)
        import security_adapter as security
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,"stage322_admin","مدير اختبار","Stage322#SecurePass")
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage322_admin'").fetchone()[0]
            self.cap=c.execute("INSERT INTO captains(captain_name) VALUES('كابتن ريت شهري')").lastrowid
            c.execute("INSERT INTO boats(boat_code,boat_name,boat_type,participant_capacity,status,is_active) VALUES('S322','قارب تجديف اختبار','ROWING',4,'AVAILABLE',1)")
            self.boat=c.execute("SELECT boat_id FROM boats WHERE boat_code='S322'").fetchone()[0]
    def tearDown(self): self.tmp.cleanup()
    def test_monthly_payroll_sums_only_completed_rowing_session_rates(self):
        db.add_rowing_session({"session_date":"2026-11-03","start_time":"08:00","end_time":"09:00","boat_id":self.boat,"captain_id":self.cap,"participants":["أحمد","محمد"]},self.user,self.path)
        db.add_rowing_session({"session_date":"2026-11-14","start_time":"08:00","end_time":"09:00","boat_id":self.boat,"captain_id":self.cap,"participants":["علي","حسن","محمود"]},self.user,self.path)
        rows=db.rowing_monthly_payroll("2026-11",self.path)
        row=next(x for x in rows if x["captain_id"]==self.cap)
        self.assertEqual(row["sessions_count"],2)
        self.assertEqual(row["accrued_amount"],190)
        self.assertEqual(row["paid_amount"],0)
        self.assertFalse(row["eligible"])
        self.assertEqual(row["remaining_amount"],190)
        self.assertEqual(row["payment_status"],"متبقي للصرف النقدي")
        db.add_captain_payment({"payment_date":"2026-11-30","captain_id":self.cap,"wage_type":"ROWING_MONTHLY","amount":190,"payment_account_code":"101"},self.user,self.path)
        with db.get_connection(self.path) as c:
            expense=c.execute("SELECT expense_id,amount,expense_account_code,activity_id FROM expenses WHERE expense_account_code='5102'").fetchone()
            self.assertIsNotNone(expense)
            self.assertEqual(float(expense['amount']),190)
            self.assertIsNotNone(expense['activity_id'])
            payment=c.execute("SELECT expense_id FROM captain_payments WHERE captain_id=? AND wage_type='ROWING_MONTHLY'",(self.cap,)).fetchone()
            self.assertEqual(payment['expense_id'],expense['expense_id'])
        row=next(x for x in db.rowing_monthly_payroll("2026-11",self.path) if x["captain_id"]==self.cap)
        self.assertEqual(row["remaining_amount"],0)
        self.assertFalse(row["eligible"])
        report=db.rowing_net_revenue_report("2026-11-01","2026-11-30",self.path)
        self.assertEqual(report["captain_wages_separate"],190)
    def test_no_session_means_no_monthly_entitlement(self):
        row=next(x for x in db.rowing_monthly_payroll("2026-11",self.path) if x["captain_id"]==self.cap)
        self.assertEqual(row["accrued_amount"],0)
        self.assertFalse(row["eligible"])

if __name__=="__main__": unittest.main()
