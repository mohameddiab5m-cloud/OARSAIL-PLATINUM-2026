import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


class Stage126CaptainWagePolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "stage126.sqlite"
        db.initialize(self.path)
        from security_adapter import create_first_admin
        with db.get_connection(self.path) as c:
            create_first_admin(c, "stage126_admin", "مدير اختبار", "Stage126#SecurePass")
            self.user = c.execute("SELECT user_id FROM users WHERE username='stage126_admin'").fetchone()[0]
            self.kayak_activity = c.execute("SELECT activity_id,revenue_account_code FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()
            self.rowing_activity = c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='ROWING'").fetchone()[0]
            self.captain = c.execute("INSERT INTO captains(captain_name) VALUES('كابتن السياسة')").lastrowid
            self.boat = c.execute("INSERT INTO boats(boat_code,boat_name,participant_capacity) VALUES('P126','مركب السياسة',4)").lastrowid

    def tearDown(self):
        self.tmp.cleanup()

    def test_kayak_daily_rate_is_paid_automatically_in_cash_on_operation(self):
        rid = db.add_revenue({
            "revenue_date": "2026-06-15", "activity_id": self.kayak_activity["activity_id"],
            "description": "تشغيل كاياك", "customer_name": "عميل", "total_amount": 900,
            "cash_amount": 900, "bank_amount": 0, "vodafone_amount": 0,
            "waffarha_amount": 0, "revenue_account_code": self.kayak_activity["revenue_account_code"],
        }, self.user, self.path)
        rates = db.record_kayak_captain_rates(rid, "Yacht Drive", 2, [self.captain], self.user,
                                               self.path, rate_value=125, pay_immediately=False)
        self.assertEqual(rates[0]["rate"], 125)
        self.assertTrue(rates[0]["paid_immediately"])
        readiness = db.get_day_close_readiness("2026-06-15", self.path)
        self.assertTrue(readiness["ready"])
        self.assertEqual(readiness["missing_kayak_payments"], [])
        with self.assertRaisesRegex(ValueError, "يُصرف تلقائيًا"):
            db.add_captain_payment({"payment_date": "2026-06-15", "captain_id": self.captain,
                "wage_type": "KAYAK_DAILY", "amount": 125, "payment_account_code": "101"}, self.user, self.path)
        with db.get_connection(self.path) as c:
            payment = c.execute("SELECT payment_id,amount,payment_account_code FROM captain_payments WHERE revenue_id=?", (rid,)).fetchone()
            self.assertIsNotNone(payment)
            self.assertEqual((float(payment["amount"]), payment["payment_account_code"]), (125.0, "101"))
            journal = c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='KAYAK_WAGE_SETTLEMENT' AND reference_id=?", (payment["payment_id"],)).fetchone()[0]
            lines = {r["account_code"]: (r["debit"], r["credit"]) for r in c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=?", (journal,))}
            self.assertEqual(lines, {"5101": (125.0, 0.0), "101": (0.0, 125.0)})
        self.assertTrue(db.assert_day_close_ready("2026-06-15", self.path))

    def test_kayak_cannot_pay_a_prior_day_rate_late(self):
        rid = db.add_revenue({
            "revenue_date": "2026-06-15", "activity_id": self.kayak_activity["activity_id"],
            "description": "تشغيل كاياك", "customer_name": "عميل", "total_amount": 900,
            "cash_amount": 900, "bank_amount": 0, "vodafone_amount": 0,
            "waffarha_amount": 0, "revenue_account_code": self.kayak_activity["revenue_account_code"],
        }, self.user, self.path)
        db.record_kayak_captain_rates(rid, "Yacht Drive", 2, [self.captain], self.user,
                                       self.path, rate_value=125)
        with self.assertRaisesRegex(ValueError, "يُصرف تلقائيًا"):
            db.add_captain_payment({"payment_date": "2026-06-16", "captain_id": self.captain,
                "wage_type": "KAYAK_DAILY", "amount": 125, "payment_account_code": "101"}, self.user, self.path)

    def _add_rowing_session(self, day="2026-06-12"):
        return db.add_rowing_session({
            "session_date": day, "start_time": "16:00", "end_time": "17:00",
            "boat_id": self.boat, "captain_id": self.captain,
            "participants": ["متدرب 1", "متدرب 2", "متدرب 3"],
        }, self.user, self.path)

    def test_rowing_session_rate_is_operational_and_monthly_wage_posts_once_when_paid(self):
        self._add_rowing_session("2026-06-12")
        self._add_rowing_session("2026-06-20")
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='ROWING_SESSION_WAGE'").fetchone()[0],0)
        pid = db.add_captain_payment({"payment_date": "2026-07-05", "captain_id": self.captain,
            "wage_type": "ROWING_MONTHLY", "amount": 200, "payment_account_code": "101"}, self.user, self.path)
        self.assertGreater(pid, 0)
        with db.get_connection(self.path) as c:
            journal = c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='ROWING_WAGE_SETTLEMENT' AND reference_id=?", (pid,)).fetchone()[0]
            lines = {r["account_code"]: (r["debit"], r["credit"]) for r in c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=?", (journal,))}
            self.assertEqual(lines, {"5102": (200.0, 0.0), "101": (0.0, 200.0)})
        with self.assertRaisesRegex(ValueError, "تسوية أجر التجديف"):
            db.add_captain_payment({"payment_date": "2026-07-06", "captain_id": self.captain,
                "wage_type": "ROWING_MONTHLY", "amount": 200, "payment_account_code": "101"}, self.user, self.path)

    def test_previous_month_payment_does_not_block_current_month_payroll_period(self):
        self._add_rowing_session("2026-05-12")
        self._add_rowing_session("2026-06-12")
        # May wages are paid in June: the actual payment date is June,
        # but the payroll period must remain May.
        may_payment = db.add_captain_payment({"payment_date": "2026-06-05",
            "payroll_period": "2026-05", "captain_id": self.captain,
            "wage_type": "ROWING_MONTHLY", "amount": 100,
            "payment_account_code": "101"}, self.user, self.path)
        self.assertGreater(may_payment, 0)
        # June wages can then be paid in July without being blocked by May.
        june_payment = db.add_captain_payment({"payment_date": "2026-07-05",
            "payroll_period": "2026-06", "captain_id": self.captain,
            "wage_type": "ROWING_MONTHLY", "amount": 100,
            "payment_account_code": "101"}, self.user, self.path)
        self.assertGreater(june_payment, may_payment)
        # A second settlement for June itself is still prohibited.
        with self.assertRaisesRegex(ValueError, "تسوية أجر التجديف"):
            db.add_captain_payment({"payment_date": "2026-07-10",
                "payroll_period": "2026-06", "captain_id": self.captain,
                "wage_type": "ROWING_MONTHLY", "amount": 100,
                "payment_account_code": "101"}, self.user, self.path)
        with db.get_connection(self.path) as c:
            periods = [r[0] for r in c.execute(
                "SELECT payroll_period FROM captain_payments WHERE captain_id=? AND wage_type='ROWING_MONTHLY' ORDER BY payment_id",
                (self.captain,)).fetchall()]
        self.assertEqual(periods, ["2026-05", "2026-06"])
        may_report = db.rowing_monthly_report("2026-05-01", "2026-05-31", self.path)
        june_report = db.rowing_monthly_report("2026-06-01", "2026-06-30", self.path)
        self.assertEqual(may_report[0]["paid_amount"], 100)
        self.assertEqual(june_report[0]["paid_amount"], 100)

    def test_wage_period_summary_keeps_kayak_daily_and_rowing_monthly_distinct(self):
        rid = db.add_revenue({
            "revenue_date": "2026-06-15", "activity_id": self.kayak_activity["activity_id"],
            "description": "تشغيل كاياك", "customer_name": "عميل", "total_amount": 900,
            "cash_amount": 900, "bank_amount": 0, "vodafone_amount": 0,
            "waffarha_amount": 0, "revenue_account_code": self.kayak_activity["revenue_account_code"],
        }, self.user, self.path)
        db.record_kayak_captain_rates(rid, "Yacht Drive", 2, [self.captain], self.user,
                                       self.path, rate_value=125)
        self._add_rowing_session("2026-06-12")
        summary = db.captain_wage_period_summary("2026-06-11", "2026-06-30", self.path)
        kayak = next(r for r in summary["kayak"] if r["captain_id"] == self.captain)
        rowing = next(r for r in summary["rowing"] if r["captain_id"] == self.captain)
        self.assertEqual((kayak["accrued_amount"], kayak["paid_amount"], kayak["remaining_amount"]), (125, 125, 0))
        self.assertEqual((rowing["accrued_amount"], rowing["paid_amount"], rowing["remaining_amount"]), (100, 0, 100))
        self.assertEqual(rowing["payment_status"], "متبقي للصرف النقدي")


if __name__ == "__main__":
    unittest.main()
