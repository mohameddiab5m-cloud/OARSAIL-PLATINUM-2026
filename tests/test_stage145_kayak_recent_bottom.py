from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")

class Stage145KayakRecentBottomTests(unittest.TestCase):
    def test_recent_panel_is_reserved_before_expanding_workspace(self):
        recent = APP.index('recent_box.pack(side="bottom", fill="x", expand=False')
        work = APP.index('work.pack(side="top", fill="both", expand=True')
        self.assertLess(recent, work)

    def test_recent_table_has_visible_rows_and_expands(self):
        self.assertIn('show="headings", height=3', APP)
        self.assertIn('tree.pack(fill="both", expand=True, padx=6, pady=4)', APP)

    def test_recent_list_tracks_selected_activity_and_date(self):
        self.assertIn('WHERE r.activity_id=? AND date(COALESCE(r.operation_date,r.revenue_date))=date(?)', APP)
        self.assertIn('recent_title.set(rtl_text(f"آخر إيرادات {activity_title} بتاريخ {display_user_date(day_iso)}"))', APP)
        self.assertIn('LIMIT 100', APP)

    def test_customer_picker_is_activity_neutral_and_editable(self):
        customer_query = APP[APP.index('customers = con.execute('):APP.index('reservations = con.execute(')]
        self.assertNotIn("segment_code='KAYAK'", customer_query)
        self.assertIn('state="normal"', APP)

    def test_version_is_consistent(self):
        version = (ROOT / "VERSION.txt").read_text().strip()
        installer = (ROOT / "installer" / "OarSailPro.iss").read_text(encoding="utf-8-sig")
        self.assertTrue(version)
        self.assertIn(f'#define MyAppVersion "{version}"', installer)
        self.assertIn('rtl_text(f"الإصدار {APP_VERSION} – المتكاملة")', APP)

if __name__ == "__main__":
    unittest.main()
