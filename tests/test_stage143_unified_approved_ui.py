from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
class Stage143UnifiedApprovedUITests(unittest.TestCase):
    def test_shared_lists_use_approved_typography_and_colors(self):
        self.assertIn('font=("Segoe UI",9)', APP)
        self.assertIn('background="#DDF5FC"', APP)
        self.assertIn('background="#FFFFFF"', APP)
    def test_action_buttons_are_framed_and_compact(self):
        self.assertIn('frame=tk.Frame(action_bar,bg=accent', APP)
        self.assertIn('font=("Segoe UI",9,"bold"),padx=6,pady=3', APP)
        self.assertIn('highlightbackground=accent', APP)
    def test_revenue_expense_rowing_and_captain_lists_share_table_page(self):
        self.assertIn('tree=self.table_page(parent,cols,rows,acts,', APP)
        for kind in ('"revenues"','"expenses"','"subscriptions"','"rowing_sessions"','"captains_pay"'):
            self.assertIn(kind, APP)
    def test_version_is_consistent(self):
        version=(ROOT/"VERSION.txt").read_text().strip()
        installer=(ROOT/"installer"/"OarSailPro.iss").read_text(encoding="utf-8-sig")
        self.assertTrue(version)
        self.assertIn(f'#define MyAppVersion "{version}"',installer)
        self.assertIn('rtl_text(f"الإصدار {APP_VERSION} – المتكاملة")',APP)
if __name__=="__main__": unittest.main()
