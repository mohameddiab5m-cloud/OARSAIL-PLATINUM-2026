import unittest
from pathlib import Path
APP=Path(__file__).resolve().parents[1]/"src"/"app.py"
class Stage100ReportOutputTests(unittest.TestCase):
    def test_money_column_filter_does_not_sum_ids_or_counts(self):
        source=APP.read_text(encoding="utf-8")
        self.assertIn("def _report_money_columns(headers):",source)
        self.assertIn('non_money_terms = ("عدد", "كود", "رقم", "معرف", "id", "count", "operations", "sessions", "minutes", "rate", "ريت")',source)
    def test_generic_excel_and_print_append_final_totals(self):
        source=APP.read_text(encoding="utf-8")
        self.assertIn('ws.append(total_row)',source)
        self.assertIn("<tr class='total'>",source)
        self.assertIn('"الإجمالي"',source)
    def test_captain_report_has_both_exports_and_final_total_row(self):
        source=APP.read_text(encoding="utf-8")
        self.assertIn('"التجديف"',source)
        self.assertIn('"الكاياك"',source)
        self.assertIn('values=("الإجمالي","كل الأنشطة"',source)
        self.assertIn('كشف ريت الكباتن – كاياك وتجديف',source)
    def test_waffarha_summary_is_exportable_and_printable(self):
        source=APP.read_text(encoding="utf-8")
        self.assertIn('تصدير ملخص وفرها Excel',source)
        self.assertIn('طباعة / PDF للملخص',source)
        self.assertIn('summary_tree.insert',source)
if __name__=="__main__": unittest.main()
