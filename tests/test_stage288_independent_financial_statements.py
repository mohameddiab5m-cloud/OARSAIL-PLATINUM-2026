import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


class Stage288IndependentFinancialStatementsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "stage288.sqlite"
        db.initialize(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_income_statement_is_posted_only_and_account_separated(self):
        with db.get_connection(self.path) as conn:
            conn.execute("INSERT INTO accounts(account_code,account_name,account_type) VALUES('T288R','إيراد اختبار مستقل','REVENUE')")
            conn.execute("INSERT INTO accounts(account_code,account_name,account_type) VALUES('T288E','مصروف اختبار مستقل','EXPENSE')")
            db.post_journal(conn, "2026-11-10", "TEST", 1, "إيراد اختبار", [("101", 100, 0), ("T288R", 0, 100)], None)
            db.post_journal(conn, "2026-11-11", "TEST", 2, "مصروف اختبار", [("T288E", 30, 0), ("101", 0, 30)], None)
        report = db.income_statement("2026-11-01", "2026-11-30", self.path)
        self.assertEqual(next(x for x in report["revenues"] if x["account_code"] == "T288R")["balance"], 100)
        self.assertEqual(next(x for x in report["expenses"] if x["account_code"] == "T288E")["balance"], 30)
        self.assertEqual(report["net_profit"], 70)

    def test_position_report_is_cumulative_as_of_date(self):
        with db.get_connection(self.path) as conn:
            conn.execute("INSERT INTO accounts(account_code,account_name,account_type) VALUES('T288A','أصل اختبار مستقل','ASSET')")
            db.post_journal(conn, "2026-11-10", "TEST", 1, "شراء أصل اختبار", [("T288A", 250, 0), ("101", 0, 250)], None)
        report = db.financial_position("2026-11-30", self.path)
        self.assertEqual(next(x for x in report["assets"] if x["account_code"] == "T288A")["balance"], 250)

    def test_ui_routes_each_financial_statement_to_dedicated_window(self):
        source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        self.assertIn("def show_financial_statement_report(", source)
        for name in ("قائمة الدخل", "قائمة المركز المالي", "قائمة التدفقات النقدية", "تقرير التغيرات في حقوق الملكية"):
            self.assertIn(f'"{name}"', source)
        self.assertIn("self.show_financial_statement_report(selected_name,date_from_text,date_to_text)", source)
        self.assertIn("self.show_general_ledger(ledger_start, current[\"end\"], code)", source)
        self.assertIn("self.show_unified_journal_detail(journal_id)", source)


if __name__ == "__main__":
    unittest.main()
