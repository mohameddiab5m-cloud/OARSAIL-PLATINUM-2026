import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


class MonthlyActivityRegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "registry.sqlite"
        db.initialize(self.path)
        import security_adapter
        with db.get_connection(self.path) as c:
            security_adapter.create_first_admin(c, "registry_admin", "مدير السجل", "Strong#Pass2026")
            self.captain = c.execute("INSERT INTO captains(captain_name) VALUES('كابتن السجل')").lastrowid
            self.customer = c.execute("INSERT INTO customers(customer_name) VALUES('عميل السجل')").lastrowid
            self.boat = c.execute("INSERT INTO boats(boat_code,boat_name,participant_capacity) VALUES('R-01','قارب التجديف',4)").lastrowid
            self.kayak_activity = c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()[0]
        self.captain = int(self.captain)
        self.customer = int(self.customer)
        self.boat = int(self.boat)

    def tearDown(self):
        self.tmp.cleanup()

    def test_kayak_registry_shows_immediate_operation_pay_and_suppresses_duplicate_payout(self):
        revenue_id = db.add_revenue({
            "revenue_date": "2026-06-12", "activity_id": self.kayak_activity,
            "description": "تشغيل كاياك", "customer_name": "عميل السجل",
            "total_amount": 300, "cash_amount": 300,
        }, 1, self.path)
        db.record_kayak_captain_rates(revenue_id, "Yacht Drive", 2, [self.captain], 1, self.path, rate_value=30)
        with db.get_connection(self.path) as c:
            auto_payment = c.execute("SELECT payment_id,revenue_id,amount FROM captain_payments WHERE wage_type='KAYAK_DAILY' AND captain_id=?", (self.captain,)).fetchone()
            self.assertIsNotNone(auto_payment)
            self.assertEqual(int(auto_payment["revenue_id"]), revenue_id)
            self.assertEqual(float(auto_payment["amount"]), 30.0)

        result = db.monthly_activity_registry("KAYAKING", "2026-06-01", "2026-06-30", self.path, date_basis="operation")
        self.assertEqual(len(result["operations"]), 1)
        self.assertEqual(result["operations"][0]["revenue_id"], revenue_id)
        self.assertEqual(result["operations"][0]["captain_wages_accrued"], 30)
        self.assertEqual(len(result["accruals"]), 1)
        self.assertEqual(result["accruals"][0]["captain_name"], "كابتن السجل")
        self.assertEqual(len(result["payments"]), 0)
        self.assertEqual(result["latest_operation"]["revenue_id"], revenue_id)
        self.assertEqual(result["latest_revenue"]["revenue_id"], revenue_id)
        self.assertTrue(result["operations"][0]["recorded_at"])

    def test_rowing_registry_lists_sessions_subscriptions_and_monthly_settlements(self):
        db.assign_customer_segment(self.customer, "ROWING", 1, self.path, source="TEST")
        subscription_id = db.add_subscription({
            "sale_date": "2026-06-12", "plan_id": 38, "customer_name": "عميل السجل",
            "customer_id": self.customer, "amount": 200, "payment_method": "Cash",
        }, 1, self.path)
        session_id = db.add_rowing_session({
            "session_date": "2026-06-12", "start_time": "16:00", "end_time": "17:00",
            "boat_id": self.boat, "captain_id": self.captain,
            "participants": [{"participant_name": "عميل السجل", "customer_id": self.customer,
                              "subscription_sale_id": subscription_id}],
        }, 1, self.path)
        db.add_captain_payment({
            "payment_date": "2026-06-30", "captain_id": self.captain,
            "wage_type": "ROWING_MONTHLY", "amount": 90, "payment_account_code": "101",
        }, 1, self.path)

        result = db.monthly_activity_registry("ROWING", "2026-06-01", "2026-06-30", self.path, date_basis="operation")
        self.assertEqual([r["rowing_session_id"] for r in result["sessions"]], [session_id])
        self.assertEqual([r["sale_id"] for r in result["subscriptions"]], [subscription_id])
        self.assertEqual(len(result["payments"]), 1)
        self.assertEqual(result["latest_operation"]["rowing_session_id"], session_id)
        # A session can be the newest operational activity, but the last revenue
        # card must point to the most recent actual sale/receipt, not a session row.
        self.assertEqual(result["latest_revenue"]["sale_id"], subscription_id)
        self.assertTrue(result["sessions"][0]["recorded_at"])

    def test_default_month_filter_uses_recorded_date_and_retains_operation_date(self):
        revenue_id = db.add_revenue({
            "revenue_date": "2026-07-10", "activity_id": self.kayak_activity,
            "description": "إيراد مسجل في يونيو بتاريخ خدمة سابق", "customer_name": "عميل السجل",
            "total_amount": 150, "cash_amount": 150,
        }, 1, self.path)
        with db.get_connection(self.path) as c:
            c.execute("UPDATE revenues SET created_at='2026-06-15 10:30:00' WHERE revenue_id=?", (revenue_id,))
        recorded = db.monthly_activity_registry("KAYAKING", "2026-06-01", "2026-06-30", self.path)
        self.assertEqual([r["revenue_id"] for r in recorded["operations"]], [revenue_id])
        self.assertEqual(recorded["date_basis"], "recorded")
        self.assertEqual(recorded["operations"][0]["operation_date"], "2026-07-10")
        operation = db.monthly_activity_registry("KAYAKING", "2026-06-01", "2026-06-30", self.path, date_basis="operation")
        self.assertEqual(operation["operations"], [])

    def test_kayak_accrual_month_filter_uses_the_assignment_registration_timestamp(self):
        revenue_id = db.add_revenue({
            "revenue_date": "2026-06-12", "activity_id": self.kayak_activity,
            "description": "إيراد سابق وريت سُجل لاحقًا", "customer_name": "عميل السجل",
            "total_amount": 300, "cash_amount": 300,
        }, 1, self.path)
        assignment = db.record_kayak_captain_rates(revenue_id, "Yacht Drive", 2, [self.captain], 1, self.path, rate_value=30)[0]
        with db.get_connection(self.path) as c:
            c.execute("UPDATE revenues SET created_at='2026-06-12 09:00:00' WHERE revenue_id=?", (revenue_id,))
            c.execute("UPDATE kayak_operation_captains SET created_at='2026-07-03 10:30:00' WHERE assignment_id=?", (assignment["assignment_id"],))
        july_registered = db.monthly_activity_registry("KAYAKING", "2026-07-01", "2026-07-31", self.path, date_basis="recorded")
        self.assertEqual(july_registered["operations"], [])
        self.assertEqual(len(july_registered["accruals"]), 1)
        self.assertEqual(july_registered["accruals"][0]["operation_date"], "2026-06-12")
        june_operated = db.monthly_activity_registry("KAYAKING", "2026-06-01", "2026-06-30", self.path, date_basis="operation")
        self.assertEqual(len(june_operated["accruals"]), 1)

    def test_monthly_registry_rejects_invalid_activity_and_period(self):
        with self.assertRaises(ValueError):
            db.monthly_activity_registry("ERGOMETER", "2026-06-01", "2026-06-30", self.path)
        with self.assertRaises(ValueError):
            db.monthly_activity_registry("KAYAKING", "2026-07-01", "2026-06-01", self.path)


if __name__ == "__main__":
    unittest.main()
