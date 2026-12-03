import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


class Stage127CashOnlyCaptainWageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "stage127.sqlite"
        db.initialize(self.path)
        from security_adapter import create_first_admin
        with db.get_connection(self.path) as c:
            create_first_admin(c, "stage127_admin", "مدير اختبار", "Stage127#SecurePass")
            self.user = c.execute("SELECT user_id FROM users WHERE username='stage127_admin'").fetchone()[0]
            self.captain = c.execute("INSERT INTO captains(captain_name) VALUES('كابتن الصندوق')").lastrowid

    def tearDown(self):
        self.tmp.cleanup()

    def test_regular_expense_api_rejects_both_captain_wage_accounts(self):
        for account in ("5101", "5102"):
            with self.subTest(account=account):
                with self.assertRaisesRegex(ValueError, "أجور الكباتن لا تُسجل من المصروفات العادية"):
                    db.add_expense({
                        "expense_date": "2026-06-15", "amount": 100, "invoice_amount": 100,
                        "discount_amount": 0, "cash_amount": 100, "bank_amount": 0,
                        "vodafone_amount": 0, "other_bank_amount": 0,
                        "expense_account_code": account, "description": "اختبار منع ازدواج الأجور"
                    }, self.user, self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM expenses").fetchone()[0], 0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries").fetchone()[0], 0)

    def test_regular_expenses_remain_available_on_other_accounts(self):
        expense_id = db.add_expense({
            "expense_date": "2026-06-15", "amount": 100, "invoice_amount": 100,
            "discount_amount": 0, "cash_amount": 100, "bank_amount": 0,
            "vodafone_amount": 0, "other_bank_amount": 0,
            "expense_account_code": "5200", "description": "مصروف تشغيل عادي"
        }, self.user, self.path)
        self.assertGreater(expense_id, 0)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM expenses").fetchone()[0], 1)
            journal = c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='EXPENSE' AND reference_id=?", (expense_id,)).fetchone()
            self.assertIsNotNone(journal)
            lines = {r["account_code"]: (r["debit"], r["credit"]) for r in c.execute(
                "SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=?", (journal["journal_id"],))}
            self.assertEqual(lines, {"5200": (100.0, 0.0), "101": (0.0, 100.0)})

    def test_correction_rejects_legacy_non_cash_captain_payment_even_when_account_not_changed(self):
        with db.get_connection(self.path) as c:
            cur = c.execute(
                "INSERT INTO captain_payments(payment_date,captain_id,wage_type,amount,notes,created_by,payment_account_code) VALUES(?,?,?,?,?,?,?)",
                ("2026-06-30", self.captain, "ROWING_MONTHLY", 100, "سجل تاريخي للاختبار", self.user, "102")
            )
            payment_id = cur.lastrowid
            db.post_journal(c, "2026-06-30", "ROWING_WAGE_SETTLEMENT", payment_id,
                "قيد تاريخي غير نقدي للاختبار", [("205", 100, 0), ("102", 0, 100)], self.user)
        with self.assertRaisesRegex(ValueError, "جميع أجور الكباتن تُصرف نقدًا من الصندوق 101 فقط"):
            db.correct_captain_payment(payment_id, {"notes": "محاولة تعديل سجل تاريخي"},
                "2026-07-01", "اختبار تطبيق قاعدة الصرف النقدي", self.user, self.path)
        with db.get_connection(self.path) as c:
            row = c.execute("SELECT payment_account_code,notes FROM captain_payments WHERE payment_id=?", (payment_id,)).fetchone()
            self.assertEqual(row["payment_account_code"], "102")
            self.assertEqual(row["notes"], "سجل تاريخي للاختبار")

    def test_captain_payment_screen_uses_locked_cash_only_field(self):
        source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        self.assertIn('("account","طريقة الصرف (ثابتة)","readonly",None,f"نقدي فقط – {cash_label}")', source)
        self.assertIn('صرف أجور الكباتن نقدًا من الصندوق فقط؛ لا توجد وسيلة دفع بديلة.', source)


if __name__ == "__main__":
    unittest.main()
