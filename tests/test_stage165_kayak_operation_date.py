from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
DB = (ROOT / 'src' / 'database.py').read_text(encoding='utf-8')

class Stage165KayakOperationDateTests(unittest.TestCase):
    def test_kayak_form_exposes_water_entry_date(self):
        self.assertIn('add_field("تاريخ نزول المياه", "water_date", 2, 1', APP)

    def test_saved_revenue_persists_operation_date_separately(self):
        self.assertIn('"operation_date":operation_date', APP)
        self.assertIn("'operation_date':'TEXT'", DB)
        self.assertIn('("operation_date", data.get("operation_date") or revenue_date)', DB)

    def test_kayak_daily_totals_follow_water_entry_date(self):
        self.assertIn('date(COALESCE(operation_date,revenue_date))=date(?)', APP)
        self.assertIn('date(COALESCE(r.operation_date,r.revenue_date))=date(?)', APP)

if __name__ == '__main__':
    unittest.main()
