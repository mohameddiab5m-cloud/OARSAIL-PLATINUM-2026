import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


class Stage287IndependentLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "stage287.sqlite"
        db.initialize(self.path)
        with db.get_connection(self.path) as conn:
            conn.execute("INSERT INTO accounts(account_code,account_name,account_type) VALUES('T287A','أصل مستقل اختبار','ASSET')")
            conn.execute("INSERT INTO accounts(account_code,account_name,account_type) VALUES('T287Z','حساب بلا حركة','EXPENSE')")
            db.post_journal(conn, "2026-10-31", "TEST", 1, "رصيد سابق مستقل", [("T287A", 100, 0), ("101", 0, 100)], None)
            db.post_journal(conn, "2026-11-10", "TEST", 2, "حركة خلال نوفمبر", [("T287A", 40, 0), ("401", 0, 40)], None)
            conn.execute("INSERT INTO journal_entries(journal_date,transaction_type,description,is_posted) VALUES(?,?,?,0)",
                         ("2026-11-15", "TEST", "قيد غير مرحل لا يدخل الميزان"))
            jid = conn.execute("SELECT MAX(journal_id) FROM journal_entries").fetchone()[0]
            conn.execute("INSERT INTO journal_lines(journal_id,account_code,debit,credit) VALUES(?,?,?,?)", (jid, "T287A", 999, 0))

    def tearDown(self):
        self.tmp.cleanup()

    def test_detailed_trial_balance_has_opening_period_and_closing_for_each_account(self):
        report = db.trial_balance_detailed(self.path, "2026-11-01", "2026-11-30")
        rows = {r["account_code"]: r for r in report["rows"]}
        asset = rows["T287A"]
        self.assertEqual(asset["opening_balance"], 100)
        self.assertEqual(asset["opening_side"], "مدين")
        self.assertEqual(asset["period_debit"], 40)
        self.assertEqual(asset["period_credit"], 0)
        self.assertEqual(asset["closing_debit_balance"], 140)
        self.assertEqual(asset["closing_credit_balance"], 0)
        self.assertEqual(rows["T287Z"]["closing_balance"], 0)
        self.assertEqual(rows["101"]["closing_credit_balance"], 100)
        self.assertEqual(rows["401"]["closing_credit_balance"], 40)
        self.assertEqual(report["totals"]["closing_difference"], 0)
        self.assertEqual(report["totals"]["period_difference"], 0)

    def test_detailed_trial_balance_without_start_includes_all_posted_history(self):
        report = db.trial_balance_detailed(self.path, None, "2026-11-30")
        rows = {r["account_code"]: r for r in report["rows"]}
        self.assertEqual(rows["T287A"]["opening_balance"], 0)
        self.assertEqual(rows["T287A"]["period_debit"], 140)
        self.assertEqual(rows["T287A"]["closing_debit_balance"], 140)

    def test_detailed_trial_balance_validates_dates(self):
        with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
            db.trial_balance_detailed(self.path, "2026/11/01", "2026-11-30")
        with self.assertRaisesRegex(ValueError, "البداية"):
            db.trial_balance_detailed(self.path, "2026-11-30", "2026-11-01")

    def test_account_statement_is_an_independent_ledger_service(self):
        report = db.account_statement_report("T287A", "2026-11-01", "2026-11-30", self.path)
        self.assertEqual(report["opening_balance"], 100)
        self.assertEqual(report["total_debit"], 40)
        self.assertEqual(report["closing_balance"], 140)

    def test_ui_exposes_independent_general_ledger_and_clickthrough_from_trial_balance(self):
        source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        self.assertIn("def show_general_ledger(", source)
        self.assertIn("def show_trial_balance_detailed(", source)
        self.assertIn("db.account_statement_report(account[\"account_code\"],start,end)", source)
        self.assertIn("db.trial_balance_detailed(date_from=start,date_to=end)", source)
        self.assertIn('"general_ledger":self.show_general_ledger', source)
        self.assertIn('if selected_name=="الأستاذ العام لكل حساب":', source)
        self.assertIn('if selected_name=="ميزان مراجعة تفصيلي بالأرصدة":', source)


if __name__ == "__main__":
    unittest.main()
