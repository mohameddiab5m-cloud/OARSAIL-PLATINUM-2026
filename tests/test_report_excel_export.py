import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "src" / "app.py"

class ReportExcelExportTests(unittest.TestCase):
    def test_reports_screen_exposes_full_excel_export(self):
        source = APP.read_text(encoding="utf-8")
        self.assertIn("تصدير جميع التقارير Excel", source)
        self.assertIn("تصدير التقرير المعروض Excel", source)
        self.assertIn("def export_full_report_xlsx(self, d1, d2):", source)
        self.assertIn('add_sheet("الإيرادات حسب النشاط"', source)
        self.assertIn('add_sheet("ميزان المراجعة"', source)
        self.assertIn('add_sheet("كباتن التجديف"', source)
        self.assertIn('add_sheet("كباتن الكاياك"', source)

if __name__ == "__main__":
    unittest.main()
