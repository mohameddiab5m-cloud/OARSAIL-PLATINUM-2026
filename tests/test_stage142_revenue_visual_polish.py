from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class Stage142RevenueVisualPolishTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')

    def test_recent_revenue_rows_use_alternating_cyan_and_white(self):
        self.assertIn('tree.tag_configure("row_even", background="#DDF5FC")', self.source)
        self.assertIn('tree.tag_configure("row_odd", background="#FFFFFF")', self.source)
        self.assertIn('tags=("row_even" if index % 2 == 0 else "row_odd",)', self.source)

    def test_platform_collection_uses_three_branded_choices(self):
        for name in ('وفرها', 'طلبات', 'Tribs'):
            self.assertIn(f'("{name}"', self.source)
        self.assertIn('جهة التحصيل / المنصة', self.source)
        self.assertIn('def choose_platform(value):', self.source)

    def test_revenue_source_buttons_have_distinct_color_frames(self):
        self.assertIn('source_frame_colors=', self.source)
        self.assertIn('highlightbackground=accent', self.source)
        self.assertIn('height=3', self.source)

    def test_version_is_consistent(self):
        self.assertIn('rtl_text(f"الإصدار {APP_VERSION} – المتكاملة")', self.source)
        self.assertIn('APP_VERSION = current_app_version()', self.source)
        self.assertTrue((ROOT / 'VERSION.txt').read_text(encoding='utf-8').strip())

if __name__ == '__main__':
    unittest.main()
