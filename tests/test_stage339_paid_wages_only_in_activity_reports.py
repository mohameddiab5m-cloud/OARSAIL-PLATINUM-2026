import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


class Stage339PaidWagesOnlyInActivityReports(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "stage339.sqlite"
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            self.captain = c.execute("INSERT INTO captains(captain_name) VALUES('كابتن اختبار')").lastrowid
            self.rowing = c.execute("SELECT activity_id FROM activities WHERE activity_name='ROWING'").fetchone()[0]
            self.kayak = c.execute("SELECT activity_id FROM activities WHERE activity_name='KAYAKING'").fetchone()[0]
            boat_id = c.execute("INSERT INTO boats(boat_name,participant_capacity) VALUES('قارب اختبار',4)").lastrowid
            c.execute("INSERT INTO rowing_sessions(session_date,start_time,end_time,duration_minutes,boat_id,captain_id,participant_count,captain_rate,status) VALUES('2026-11-03','16:00','17:00',60,?,?,1,90,'COMPLETED')", (boat_id,self.captain))
            c.execute("INSERT INTO captain_payments(payment_date,captain_id,wage_type,amount,notes,payment_account_code) VALUES('2026-11-07',?,'ROWING_MONTHLY',300,'صرف فعلي','101')", (self.captain,))
            c.execute("INSERT INTO revenues(revenue_date,operation_date,activity_id,description,customer_name,total_amount,cash_amount,revenue_account_code) VALUES('2026-11-03','2026-11-03',?,'إيراد تجديف','عميل',1000,1000,'401')", (self.rowing,))
            c.execute("INSERT INTO revenues(revenue_date,operation_date,activity_id,description,customer_name,total_amount,cash_amount,revenue_account_code) VALUES('2026-11-03','2026-11-03',?,'إيراد كاياك','عميل',500,500,'402')", (self.kayak,))
            kayak_revenue_id = c.execute("SELECT MAX(revenue_id) FROM revenues WHERE activity_id=?", (self.kayak,)).fetchone()[0]
            c.execute("INSERT INTO kayak_operation_captains(revenue_id,captain_id,rate,rate_date,operation_type,participants) VALUES(?,?,90,'2026-11-03','Kayaking Ride',1)", (kayak_revenue_id,self.captain))
            c.execute("INSERT INTO captain_payments(payment_date,captain_id,wage_type,amount,notes,payment_account_code) VALUES('2026-11-08',?,'KAYAK_DAILY',90,'صرف كاياك فعلي','101')", (self.captain,))

    def tearDown(self):
        self.tmp.cleanup()

    def test_rowing_daily_report_uses_payment_date_not_session_rate(self):
        report = db.daily_activity_net_report('ROWING', '2026-11-03', '2026-11-03', self.path)
        self.assertEqual(report['totals']['captain_wages'], 0)
        paid_day = db.daily_activity_net_report('ROWING', '2026-11-07', '2026-11-07', self.path)
        self.assertEqual(paid_day['totals']['captain_wages'], 300)

    def test_kayak_daily_report_counts_immediate_operational_rate_once(self):
        operation_day = db.daily_activity_net_report('KAYAKING', '2026-11-03', '2026-11-03', self.path)
        self.assertEqual(operation_day['totals']['captain_wages'], 90)
        payment_day = db.daily_activity_net_report('KAYAKING', '2026-11-08', '2026-11-08', self.path)
        self.assertEqual(payment_day['totals']['captain_wages'], 90)

    def test_rowing_pnl_does_not_expense_session_rates(self):
        report = db.rowing_net_revenue_report('2026-11-03', '2026-11-03', self.path)
        self.assertEqual(report['captain_wages_separate'], 0)
        paid_report = db.rowing_net_revenue_report('2026-11-07', '2026-11-07', self.path)
        self.assertEqual(paid_report['captain_wages_separate'], 300)


if __name__ == '__main__':
    unittest.main()
