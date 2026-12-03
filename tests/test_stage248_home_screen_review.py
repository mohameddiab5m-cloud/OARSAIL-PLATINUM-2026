import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "src" / "app.py"

class HomeScreenReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = APP.read_text(encoding="utf-8")

    def test_initial_dashboard_has_direct_home_menu_entry(self):
        dashboard = self.source[self.source.index("    def dashboard(self):"):self.source.index("    def _queue_nile_resize(")]
        self.assertIn('(\"القائمة الرئيسية\",lambda:self.open_workspace_page(\"الرئيسية\",\"home\"))', dashboard)

    def test_home_operations_group_retains_twelve_buttons(self):
        start = self.source.index('("الحجوزات والعمليات"')
        end = self.source.index(']),', start)
        group = self.source[start:end]
        entries = group.split('[', 1)[1]
        self.assertEqual(sum(1 for line in entries.splitlines() if line.lstrip().startswith('("')), 12)
        self.assertIn('("كشف ريتات وأجور الكباتن – كاياك وتجديف","wages","captain_rates")', group)

    def test_home_menu_buttons_use_two_columns_and_six_rows(self):
        home = self.source[self.source.index("    def home_tab("):self.source.index("    def daily_operations_page(")]
        self.assertIn('tilegrid.columnconfigure(0,weight=1,uniform="home_buttons")', home)
        self.assertIn('tilegrid.columnconfigure(1,weight=1,uniform="home_buttons")', home)
        self.assertIn('for fixed_row in range(6):', home)
        self.assertIn('rr,cc=divmod(j,2)', home)

    def test_captain_rate_button_opens_dedicated_register(self):
        self.assertIn('"captain_rates":self.show_kayak_captain_rates', self.source)

if __name__ == "__main__":
    unittest.main()
