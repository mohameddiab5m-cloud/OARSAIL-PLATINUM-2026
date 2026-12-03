import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
from security_adapter import create_first_admin


class Stage358RowingMonthlyRateAutoPaymentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "stage358.sqlite"
        db.initialize(self.path)
        with db.get_connection(self.path) as conn:
            create_first_admin(conn, "stage358_admin", "مدير اختبار", "Stage358#SecurePass")
            self.user = conn.execute("SELECT user_id FROM users WHERE username='stage358_admin'").fetchone()[0]
            self.captain = conn.execute("INSERT INTO captains(captain_name) VALUES('كابتن نهاية الشهر')").lastrowid
            self.boat = conn.execute("SELECT boat_id FROM boats WHERE COALESCE(is_active,1)=1 AND participant_capacity>=4 ORDER BY boat_id LIMIT 1").fetchone()[0]

    def tearDown(self):
        self.tmp.cleanup()

    def add_session(self, day):
        return db.add_rowing_session({
            "session_date": day, "start_time": "16:00", "end_time": "17:00",
            "boat_id": self.boat, "captain_id": self.captain,
            "participants": ["متدرب 1", "متدرب 2", "متدرب 3"],
        }, self.user, self.path)

    def test_monthly_rate_is_visible_for_cash_payout_but_not_a_payable(self):
        self.add_session("2026-11-03")
        self.add_session("2026-11-20")
        payroll = db.rowing_monthly_payroll("2026-11", self.path)
        row = next(x for x in payroll if x["captain_id"] == self.captain)
        self.assertEqual(row["sessions_count"], 2)
        self.assertEqual(row["accrued_amount"], 200.0)
        self.assertEqual(row["paid_amount"], 0.0)
        self.assertEqual(row["remaining_amount"], 200.0)
        self.assertEqual(row["payment_status"], "متبقي للصرف النقدي")
        with db.get_connection(self.path) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='ROWING_SESSION_WAGE'").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='ROWING_WAGE_SETTLEMENT'").fetchone()[0], 0)

    def test_month_end_cash_payment_must_match_session_rate_and_clears_tracking_balance(self):
        self.add_session("2026-11-03")
        self.add_session("2026-11-20")
        with self.assertRaisesRegex(ValueError, "إجمالي ريت جلسات الشهر المسجل"):
            db.add_captain_payment({"payment_date": "2026-11-30", "captain_id": self.captain,
                "wage_type": "ROWING_MONTHLY", "amount": 190, "payment_account_code": "101"}, self.user, self.path)
        payment_id = db.add_captain_payment({"payment_date": "2026-11-30", "captain_id": self.captain,
            "wage_type": "ROWING_MONTHLY", "amount": 200, "payment_account_code": "101"}, self.user, self.path)
        self.assertGreater(payment_id, 0)
        row = next(x for x in db.rowing_monthly_payroll("2026-11", self.path) if x["captain_id"] == self.captain)
        self.assertEqual(row["accrued_amount"], 200.0)
        self.assertEqual(row["paid_amount"], 200.0)
        self.assertEqual(row["remaining_amount"], 0.0)
        self.assertEqual(row["payment_status"], "مدفوع بالكامل")
        with db.get_connection(self.path) as conn:
            journal_id = conn.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='ROWING_WAGE_SETTLEMENT' AND reference_id=?", (payment_id,)).fetchone()[0]
            lines = {r["account_code"]: (r["debit"], r["credit"]) for r in conn.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=?", (journal_id,))}
            self.assertEqual(lines, {"5102": (200.0, 0.0), "101": (0.0, 200.0)})
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='ROWING_SESSION_WAGE'").fetchone()[0], 0)

    def test_payment_form_auto_fills_monthly_rate_from_selected_captain(self):
        source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        self.assertIn("payroll=db.rowing_monthly_payroll(month_label)", source)
        self.assertIn("av.set(f\"{amount:.2f}\")", source)
        self.assertIn("لا يُنشأ قيد مديونية أثناء تسجيل الجلسات", source)


if __name__ == "__main__":
    unittest.main()
