from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class Stage139RevenueToolbarTests(unittest.TestCase):
    def test_revenue_screen_has_full_action_toolbar_and_kayak_rate_shortcut(self):
        source = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
        start = source.index('def revenue_entry_page(')
        end = source.index('\n    def ', start + 10)
        page = source[start:end]
        for label in ('"جديد"', '"عرض"', '"تعديل"', '"حذف"', '"طباعة"', '"Excel"', '"PDF"', '"تحديث"', '"فتح ريت الكباتن"', '"تسجيل ريت العملية"'):
            self.assertIn(label, page)
        self.assertIn('self.show_kayak_captain_rates', page)
        self.assertIn('self.assign_selected_kayak_captain_rates', page)

    def test_recent_revenue_tree_is_wired_to_existing_selection_actions(self):
        source = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
        self.assertIn('self.current_workspace_tree=tree', source)
        self.assertIn('self.current_workspace_columns=list(cols)', source)
        self.assertIn('recent_tree["widget"]=tree', source)

if __name__ == '__main__':
    unittest.main()
