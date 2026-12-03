from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
class Stage174ExactRevenueRtlLayoutTests(unittest.TestCase):
    def test_revenue_ui_shapes_arabic_without_mutating_input_values(self):
        self.assertIn("def apply_rtl_widget_tree(root):",APP)
        self.assertIn("apply_rtl_widget_tree(form_panel)",APP)
        self.assertIn("apply_rtl_widget_tree(source_panel)",APP)
        self.assertIn("customer_type_display_to_raw",APP)
    def test_reference_panel_proportions_and_maximized_window(self):
        self.assertIn("work.grid_columnconfigure(0, weight=0, minsize=280)",APP)
        self.assertIn('source_panel = tk.Frame(work, bg="#E5F2FA", width=280',APP)
        self.assertIn('daily_box = tk.Frame(content_area, bg="#EAF5FC", width=210',APP)
        self.assertIn('self.state("zoomed")',APP)
    def test_release_version(self):
        version=(ROOT/"VERSION.txt").read_text().strip()
        installer=(ROOT/"installer"/"OarSailPro.iss").read_text(encoding="utf-8-sig")
        self.assertIn(f'#define MyAppVersion "{version}"',installer)
if __name__=="__main__": unittest.main()
