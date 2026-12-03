from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
DB = (ROOT / 'src' / 'database.py').read_text(encoding='utf-8')

class Stage208RevenueFormWorkflowTests(unittest.TestCase):
    def test_rowing_has_compact_distinct_actions(self):
        self.assertIn('("عميل جديد", add_rowing_customer_and_refresh', APP)
        self.assertIn('("تسجيل سيشن", self.add_rowing_session', APP)
        self.assertIn('("تسجيل اشتراك", self.add_subscription', APP)
        self.assertIn('width=action_width, padx=4, pady=2', APP)

    def test_new_rowing_customer_refreshes_after_dialog_destroy(self):
        self.assertIn('customer_dialog.bind("<Destroy>"', APP)
        self.assertIn('return self.dialog("إضافة عميل / متدرب",fields,fn)', APP)

    def test_duplicate_rowing_customer_button_removed_from_form_body(self):
        start = APP.index('def show_form(code):')
        end = APP.index('activity = activity_by_code.get(code)', start)
        self.assertNotIn('text="＋ عميل جديد"', APP[start:end])

    def test_boat_rental_duration_is_derived_from_start_and_end(self):
        self.assertIn('def sync_rental_hours(*_):', APP)
        self.assertIn('vars_["rental_start"].trace_add("write", sync_rental_hours)', APP)
        self.assertIn('vars_["rental_end"].trace_add("write", sync_rental_hours)', APP)

    def test_boat_rental_stores_service_revenue_not_lessor_cost(self):
        self.assertIn('"rental_cost":0', APP)
        self.assertIn('"hourly_rate":unit,"rental_hours":rental_hours', APP)
        self.assertIn('def add_boat_rental_revenue_details(', DB)

if __name__ == '__main__':
    unittest.main()
