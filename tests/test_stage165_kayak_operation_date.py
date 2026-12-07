from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
DB = (ROOT / 'src' / 'database.py').read_text(encoding='utf-8')

class Stage165KayakOperationDateTests(unittest.TestCase):
    def test_kayak_form_uses_single_operation_date(self):
        block=APP.split("def open_direct_activity_registration",1)[1].split("def daily_operations_page",1)[0]
        self.assertIn('field(content,"تاريخ العملية",date_var', block)
        self.assertNotIn('water_date', block)
        self.assertNotIn('تاريخ نزول المياه', block)

    def test_saved_revenue_persists_operation_date_separately(self):
        self.assertIn('"operation_date":operation_date', APP)
        self.assertIn("'operation_date':'TEXT'", DB)
        self.assertIn('("operation_date", data.get("operation_date") or revenue_date)', DB)

    def test_kayak_daily_totals_follow_water_entry_date(self):
        self.assertIn('date(COALESCE(operation_date,revenue_date))=date(?)', APP)
        self.assertIn('date(COALESCE(r.operation_date,r.revenue_date))=date(?)', APP)

if __name__ == '__main__':
    unittest.main()
