from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class Stage276DirectFormShortcutTests(unittest.TestCase):
    def test_direct_kayak_and_rowing_forms_have_expense_register_and_new_expense_actions(self):
        source = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
        start = source.index('    def open_direct_activity_registration(')
        end = source.index('    def daily_operations_page(', start)
        page = source[start:end]
        self.assertIn('text="فتح المصروفات"', page)
        self.assertIn('self.open_workspace_page("سجل المصروفات","expenses")', page)
        self.assertIn('text="إضافة مصروف"', page)
        self.assertIn('command=self.add_expense', page)

    def test_each_activity_has_its_correct_captain_wage_shortcut(self):
        source = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
        start = source.index('    def open_direct_activity_registration(')
        end = source.index('    def daily_operations_page(', start)
        page = source[start:end]
        self.assertIn('text="فتح ريت الكباتن"', page)
        self.assertIn('command=self.show_kayak_captain_rates', page)
        self.assertIn('text="صرف أجور كباتن التجديف الشهرية"', page)
        self.assertIn('command=self.add_rowing_monthly_captain_payment', page)

    def test_stage_version_is_consistent(self):
        version = (ROOT / 'VERSION.txt').read_text(encoding='utf-8').strip()
        source = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
        self.assertIn('APP_VERSION = current_app_version()', source)
        self.assertIn(f'return "{version}"', source)
        self.assertIn('APP_STAGE = 406', source)

if __name__ == '__main__':
    unittest.main()
