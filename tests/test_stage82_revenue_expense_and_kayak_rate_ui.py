import unittest
from pathlib import Path

class Stage82RevenueExpenseAndKayakRateUITests(unittest.TestCase):
    def test_revenue_expense_edit_and_kayak_rate_report_are_exposed(self):
        source=(Path(__file__).resolve().parents[1]/"src"/"app.py").read_text(encoding="utf-8")
        self.assertIn('("تعديل بيانات المحدد",lambda:self.edit_selected_record_fields("revenues"))',source)
        self.assertIn('("تعديل بيانات المحدد",lambda:self.edit_selected_record_fields("expenses"))',source)
        self.assertIn('("كشف ريت كباتن الكاياك",self.show_kayak_captain_rates)',source)
        self.assertIn('("كشف ريتات وأجور الكباتن – كاياك وتجديف","wages","captain_rates")',source)
        self.assertIn('def show_kayak_captain_rates(self):',source)
        self.assertIn("KAYAK_DAILY",source)
        self.assertIn("المتبقي",source)

if __name__=="__main__": unittest.main()
