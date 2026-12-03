import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as security


class Stage283UnifiedJournalAndCashFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "journal.sqlite"
        db.initialize(self.path)
        with db.get_connection(self.path) as conn:
            security.create_first_admin(conn, "journal_admin", "مدير اليومية", "JournalPass#2026Strong")
            self.user_id = conn.execute("SELECT user_id FROM users WHERE username='journal_admin'").fetchone()[0]

    def tearDown(self):
        self.tmp.cleanup()

    def test_cash_flow_summary_is_based_on_posted_journals_and_selected_dates(self):
        db.add_manual_journal({
            "journal_date": "2026-11-10", "description": "تحصيل كاياك نقدي",
            "account_1": "101", "debit_1": 500, "credit_1": 0,
            "account_2": "402", "debit_2": 0, "credit_2": 500,
        }, self.user_id, self.path)
        db.add_manual_journal({
            "journal_date": "2026-11-11", "description": "صرف مصروف تشغيلي نقدي",
            "account_1": "5101", "debit_1": 200, "credit_1": 0,
            "account_2": "101", "debit_2": 0, "credit_2": 200,
        }, self.user_id, self.path)
        db.add_manual_journal({
            "journal_date": "2026-10-31", "description": "حركة خارج الفترة",
            "account_1": "101", "debit_1": 900, "credit_1": 0,
            "account_2": "402", "debit_2": 0, "credit_2": 900,
        }, self.user_id, self.path)
        result = db.cash_flow_statement("2026-11-01", "2026-11-30", self.path)
        self.assertEqual(result["operating_inflows"], 500)
        self.assertEqual(result["operating_outflows"], 200)
        self.assertEqual(result["net_operating"], 300)
        self.assertEqual(result["net_change"], 300)
        self.assertEqual(len(result["details"]), 2)

    def test_unified_journal_screen_contains_parallel_debit_credit_and_period_controls(self):
        source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        start = source.index("    def unified_journal_page(")
        end = source.index("    def show_unified_journal_detail(", start)
        page = source[start:end]
        for caption in ("التاريخ", "الحساب المدين", "مبلغ المدين", "الحساب الدائن", "مبلغ الدائن", "عرض الفترة", "إجمالي المدين", "إجمالي الدائن", "الفرق"):
            self.assertIn(caption, page)
        self.assertIn("journal_date", page)
        self.assertIn("export_treeview_xlsx", page)
        self.assertIn("print_treeview", page)
        self.assertIn("show_unified_journal_detail", page)

    def test_cash_flow_report_is_selectable_from_reports_center(self):
        source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        self.assertIn('"قائمة التدفقات النقدية"', source)
        self.assertIn("db.cash_flow_statement(date_from,date_to)", source)


if __name__ == "__main__":
    unittest.main()
