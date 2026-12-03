from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class Stage115WaffarhaQuickAccessTests(unittest.TestCase):
    def test_report_selector_shows_all_choices_and_direct_button_exists(self):
        app = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
        self.assertIn('width=24,height=12', app)
        self.assertIn('width=48,height=18', app)
        self.assertIn('def refresh_report_choices', app)
        self.assertIn('report_combo.bind("<<ComboboxSelected>>",select_report_choice)', app)
        self.assertIn('text="فتح تقرير وفرها"', app)
        self.assertIn('self.show_waffarha_receivables_report(start.get(), end.get())', app)

    def test_version_is_consistent(self):
        version = (ROOT / 'VERSION.txt').read_text(encoding='utf-8').strip()
        installer = (ROOT / 'installer' / 'OarSailPro.iss').read_text(encoding='utf-8')
        app = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
        self.assertRegex(version, r'^71\.\d+\.\d+$')
        self.assertIn(f'#define MyAppVersion "{version}"', installer)
        self.assertIn('rtl_text(f"الإصدار {APP_VERSION} – المتكاملة")', app)

if __name__ == '__main__':
    unittest.main()
