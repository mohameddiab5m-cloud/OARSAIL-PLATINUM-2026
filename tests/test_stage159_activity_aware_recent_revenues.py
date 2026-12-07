from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")


class Stage159ActivityAwareRecentRevenueTests(unittest.TestCase):
    def test_recent_title_tracks_selected_activity(self):
        self.assertIn('recent_title.set(rtl_text(f"آخر إيرادات {activity_title} بتاريخ {display_user_date(day_iso)}"))', APP)
        self.assertIn('def rtl_text(value):', APP)
        self.assertIn('"ROWING": "التجديف"', APP)
        self.assertIn('"KAYAKING": "الكاياك"', APP)

    def test_switching_to_rowing_refreshes_recent_panel_before_rowing_shortcut_returns(self):
        start = APP.index('        def show_form(code):')
        end = APP.index('        source_buttons = [', start)
        body = APP[start:end]
        self.assertLess(body.index('current["code"] = code'), body.index('refresh_recent()'))
        self.assertLess(body.index('refresh_recent()'), body.index('if code == "ROWING":'))

    def test_rowing_recent_list_includes_subscription_sales_and_direct_revenue(self):
        self.assertIn('FROM subscription_sales ss', APP)
        self.assertIn("'اشتراك تجديف شهري'", APP)
        self.assertIn("'سيشن تجديف مباشر'", APP)
        self.assertIn("'إيراد مباشر - التجديف' AS record_type", APP)
        self.assertIn("ss.status<>'CANCELLED'", APP)

    def test_rowing_sessions_are_not_misrepresented_as_cash_revenue(self):
        self.assertIn('without\n                    # treating attendance/session records as cash revenue.', APP)
        self.assertNotIn('FROM rowing_sessions rs', APP[APP.index('        def refresh_recent():'):APP.index('        def show_form(code):')])


if __name__ == "__main__":
    unittest.main()
