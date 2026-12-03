import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "src" / "app.py"

class Stage28ManagementDashboardTests(unittest.TestCase):
    def test_reports_screen_has_daily_and_monthly_kpis(self):
        source = APP.read_text(encoding="utf-8")
        self.assertIn("لوحة المؤشرات اليومية والشهرية", source)
        self.assertIn("إيرادات اليوم", source)
        self.assertIn("مصروفات اليوم", source)
        self.assertIn("ربح / خسارة اليوم", source)
        self.assertIn("إيرادات الشهر", source)
        self.assertIn("مصروفات الشهر", source)
        self.assertIn("ربح / خسارة الشهر", source)

    def test_kpis_refresh_from_reporting_summary(self):
        source = APP.read_text(encoding="utf-8")
        self.assertIn("def refresh_kpis():", source)
        self.assertIn("db.income_statement(today.isoformat(),today.isoformat())", source)
        self.assertIn("db.income_statement(month_start.isoformat(),today.isoformat())", source)
        self.assertIn("تحديث مؤشرات اليوم والشهر", source)

if __name__ == "__main__":
    unittest.main()
