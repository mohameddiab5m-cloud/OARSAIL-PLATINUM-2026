from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
class Stage159KayakLayoutFitTests(unittest.TestCase):
    def test_daily_rail_is_fixed_and_cannot_expand_from_tree_columns(self):
        self.assertIn('daily_box = tk.Frame(content_area, bg="#EAF5FC", width=210', APP)
        self.assertIn('daily_box.grid_propagate(False)', APP)
        self.assertIn('captain_tree.column(col,width=captain_widths[col],minwidth=captain_widths[col]', APP)
        self.assertIn('captain_widths={"captain":105,"operations":48,"rate":75}', APP)
    def test_recent_panel_is_compact_and_visible(self):
        self.assertIn('recent_box.pack(side="bottom", fill="x", expand=False', APP)
        self.assertIn('columns=cols, show="headings", height=3', APP)
    def test_source_picker_has_reference_width(self):
        self.assertIn('work.grid_columnconfigure(0, weight=0, minsize=280)', APP)
        self.assertIn('source_panel.grid_propagate(False)', APP)
    def test_release_version(self):
        version=(ROOT/"VERSION.txt").read_text().strip()
        installer=(ROOT/"installer"/"OarSailPro.iss").read_text(encoding="utf-8-sig")
        self.assertIn(f'#define MyAppVersion "{version}"',installer)
if __name__=="__main__": unittest.main()
