from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")

class Stage141CompactWorkspaceUITests(unittest.TestCase):
    def test_action_buttons_use_compact_padding_and_readable_floor(self):
        self.assertIn('kwargs.setdefault("padx", 7)', APP)
        self.assertIn('kwargs.setdefault("pady", 4)', APP)
        self.assertIn('max(9, int(supplied_font[1]) - 1)', APP)

    def test_ttk_buttons_are_compact(self):
        self.assertIn('padding=(7, 4)', APP)
        self.assertIn('font=("Segoe UI", 10, "bold")', APP)

    def test_workspace_rails_are_narrower_to_expand_data_area(self):
        self.assertIn('minsize=198', APP)
        self.assertIn('width=198)', APP)

    def test_tables_keep_readable_density(self):
        self.assertIn('rowheight=26', APP)

    def test_version_is_consistent(self):
        version = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
        installer = (ROOT / "installer" / "OarSailPro.iss").read_text(encoding="utf-8-sig")
        self.assertIn(f'#define MyAppVersion "{version}"', installer)
        self.assertIn('rtl_text(f"الإصدار {APP_VERSION} – المتكاملة")', APP)

if __name__ == "__main__":
    unittest.main()
