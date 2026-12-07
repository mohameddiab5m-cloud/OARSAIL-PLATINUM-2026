import tempfile
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


class Stage295CaptainPaymentCancellationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "stage295.sqlite"
        self.backup_dir = Path(self.tmp.name) / "backups"
        self.old_backup_dir = db.BACKUP_DIR
        db.BACKUP_DIR = self.backup_dir
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO captains(captain_name) VALUES('كابتن مرحلة 295')")
            self.captain = c.execute("SELECT captain_id FROM captains WHERE captain_name='كابتن مرحلة 295'").fetchone()[0]
            c.execute("INSERT INTO customers(customer_name,phone) VALUES('عميل مرحلة 295','01000000000')")
            self.customer = c.execute("SELECT customer_id FROM customers WHERE customer_name='عميل مرحلة 295'").fetchone()[0]
            self.activity = c.execute("SELECT activity_id FROM activities WHERE activity_name='KAYAKING'").fetchone()[0]
        revenue = db.add_reception_revenue({
            "operation_date": "2026-11-15", "customer_id": self.customer,
            "activity_id": self.activity, "participants": 5, "total_amount": 500,
            "operation_type": "Yacht Drive", "description": "تشغيل اختبار Stage295",
            "cash_amount": 500,
        }, None, self.path)
        self.revenue_id = revenue["revenue_id"]
        db.record_kayak_captain_rates(self.revenue_id, "Yacht Drive", 5, [self.captain], None, self.path)

    def tearDown(self):
        db.BACKUP_DIR = self.old_backup_dir
        self.tmp.cleanup()

    def test_cancellation_preserves_original_posts_balanced_reversal_and_allows_repayment(self):
        # The operation itself creates the immediate cash payment; use that
        # original payment for the cancellation scenario rather than creating
        # a second (duplicate) stand-alone kayak payout.
        with db.get_connection(self.path) as c:
            payment_row = c.execute("""SELECT payment_id FROM captain_payments
                WHERE revenue_id=? AND captain_id=? AND wage_type='KAYAK_DAILY'
                AND NOT EXISTS (SELECT 1 FROM captain_payment_cancellations x
                    WHERE x.payment_id=captain_payments.payment_id)
                ORDER BY payment_id DESC LIMIT 1""", (self.revenue_id, self.captain)).fetchone()
        self.assertIsNotNone(payment_row)
        payment_id = payment_row["payment_id"]
        result = db.cancel_captain_payment(payment_id, "2026-11-30", "إلغاء تجريبي معتمد", None, self.path)
        with db.get_connection(self.path) as c:
            payment = c.execute("SELECT amount FROM captain_payments WHERE payment_id=?", (payment_id,)).fetchone()
            original = c.execute("SELECT journal_id,is_posted FROM journal_entries WHERE transaction_type='KAYAK_WAGE_SETTLEMENT' AND reference_id=?", (payment_id,)).fetchone()
            reversal_count = c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='CAPTAIN_PAYMENT_CANCELLATION' AND reference_id=?", (payment_id,)).fetchone()[0]
            cancel_row = c.execute("SELECT original_amount,original_journal_id,reversal_journal_id FROM captain_payment_cancellations WHERE payment_id=?", (payment_id,)).fetchone()
        self.assertEqual(payment["amount"], 60)
        self.assertEqual(original['is_posted'], 0)
        self.assertEqual(reversal_count, 0)
        self.assertEqual(result["original_amount"], 60)
        self.assertEqual(tuple(cancel_row), (60, result["original_journal_id"], result["original_journal_id"]))
        self.assertIsNone(result['reversal_journal_id'])
        self.assertTrue(Path(result["backup_path"]).exists())
        registry = db.monthly_activity_registry("KAYAKING", "2026-11-01", "2026-11-30", self.path, "operation")
        self.assertEqual(registry["paid_total"], 0)
        with self.assertRaisesRegex(ValueError, "سبق إلغاء"):
            db.cancel_captain_payment(payment_id, "2026-11-30", "إلغاء مكرر", None, self.path)
        # A cancelled daily payment no longer blocks a legitimate replacement payout.
        replacement_id = db.add_captain_payment({
            "payment_date": "2026-11-15", "captain_id": self.captain,
            "wage_type": "KAYAK_DAILY", "amount": 60, "payment_account_code": "101",
        }, None, self.path)
        self.assertNotEqual(replacement_id, payment_id)


if __name__ == "__main__":
    unittest.main()
