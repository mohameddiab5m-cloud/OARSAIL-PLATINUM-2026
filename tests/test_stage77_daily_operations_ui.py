from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
class Stage77DailyOperationsUITests(unittest.TestCase):
    def test_home_exposes_kayak_and_rowing_daily_open_close(self):
        app=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('فتح وإغلاق يوم التجديف',app)
        self.assertIn('فتح وإغلاق يوم الكاياك',app)
        self.assertIn('daily_operations_page',app)
    def test_daily_operation_controls_use_activity_permissions(self):
        app=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('self.authorize("subscriptions" if activity_code=="ROWING" else "kayak_revenue","create")',app)
        self.assertIn('self.authorize("subscriptions" if activity_code=="ROWING" else "kayak_revenue","edit")',app)
if __name__=='__main__': unittest.main()
