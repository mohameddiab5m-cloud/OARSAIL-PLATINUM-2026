from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
class Stage173ApprovedRevenueLayoutTests(unittest.TestCase):
    def test_nine_sources_use_dynamic_equal_rows(self):
        block=APP[APP.index("source_buttons = ["):APP.index("source_grid =",APP.index("source_buttons = ["))]
        self.assertEqual(block.count("(\""),9)
        for label in ("الكاياك","التجديف","الأرجوميتر","SUP","اليوجا","اللانش","تأجير المراكب","إيجار الجيم","إيرادات أخرى"):
            self.assertIn(label,block)
        self.assertIn("source_row_count=(len(source_buttons)+1)//2",APP)
        self.assertIn("source_grid.grid_rowconfigure(source_row, weight=1, uniform=\"source_tiles\")",APP)
    def test_reference_proportions_and_recent_table(self):
        self.assertIn("minsize=280",APP)
        self.assertIn("width=280",APP)
        self.assertIn("columns=cols, show=\"headings\", height=3",APP)
    def test_release_version(self):
        version=(ROOT/"VERSION.txt").read_text().strip()
        installer=(ROOT/"installer"/"OarSailPro.iss").read_text(encoding="utf-8-sig")
        self.assertIn(f'#define MyAppVersion "{version}"',installer)
if __name__=="__main__": unittest.main()
