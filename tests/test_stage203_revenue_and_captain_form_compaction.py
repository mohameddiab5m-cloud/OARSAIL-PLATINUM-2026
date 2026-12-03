from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
class Stage203RevenueAndCaptainFormCompactionTests(unittest.TestCase):
    def test_all_revenue_activity_forms_use_narrow_daily_summary_rail(self):
        self.assertIn('content_area.grid_columnconfigure(0, weight=0, minsize=210)', APP)
        self.assertIn('daily_box = tk.Frame(content_area, bg="#EAF5FC", width=210', APP)
        self.assertIn('daily_box.grid_propagate(False)', APP)
        self.assertIn('captain_widths={"captain":105,"operations":48,"rate":75}', APP)
    def test_captain_rate_dialog_fits_common_screens_and_keeps_five_rows(self):
        start=APP.index('    def open_kayak_captain_rate_dialog(')
        end=APP.index('\n    def reception_rowing_menu(',start)
        form=APP[start:end]
        self.assertIn('width=min(1080,max(840,sw-100)); height=min(700,max(560,sh-100))',form)
        self.assertIn('win.minsize(900,580)',form)
        self.assertIn('for idx in range(5):',form)
        self.assertIn('text="حفظ ريت الكباتن"',form)
        self.assertIn('def update_total(*_):',form)
    def test_release_version_unchanged(self):
        version=(ROOT/"VERSION.txt").read_text().strip()
        installer=(ROOT/"installer"/"OarSailPro.iss").read_text(encoding="utf-8-sig")
        self.assertRegex(version,r"^71\.\d+\.\d+$")
        self.assertIn(f'#define MyAppVersion "{version}"',installer)
if __name__=="__main__": unittest.main()
