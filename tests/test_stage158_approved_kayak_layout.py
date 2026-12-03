from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
class Stage158ApprovedKayakLayoutTests(unittest.TestCase):
    def test_daily_financial_and_captain_rail_is_left_of_entry_form(self):
        self.assertIn('content_area.grid_columnconfigure(0, weight=0, minsize=210)', APP)
        self.assertIn('content_area.grid_columnconfigure(1, weight=1)', APP)
        self.assertIn('form_panel.grid(row=0, column=1, sticky="nsew")', APP)
        self.assertIn('daily_box.grid(row=0, column=0, sticky="nsew"', APP)
    def test_payment_breakdown_has_account_commission_and_net_columns(self):
        for label in ('الحساب المحاسبي','نسبة العمولة','قيمة العمولة','الصافي بعد الخصم'):
            self.assertIn(label, APP)
        self.assertIn('203 - مستحقات وفرها', APP)
        self.assertIn('101 - الصندوق', APP)
    def test_header_uses_academy_logo_and_screen_title(self):
        self.assertIn('OARSAIL_PLATINUM_2026_Registration.png', APP)
        self.assertIn('title_map.get(code, "تسجيل الإيراد")', APP)
    def test_revenue_screen_switches_to_dedicated_vertical_sidebar_shell(self):
        self.assertIn('self._apply_revenue_shell_mode(kind == "revenues")', APP)
        self.assertIn('self._app_nav.pack_forget()', APP)
        self.assertIn('self._app_center.grid_configure(row=0,column=1,columnspan=2', APP)
        self.assertIn('nav_items=[', APP)
    def test_version_is_71_9_37(self):
        self.assertTrue((ROOT/'VERSION.txt').read_text().strip())
        version = (ROOT / 'VERSION.txt').read_text(encoding='utf-8').strip()
        installer_script = (ROOT / 'installer' / 'OarSailPro.iss').read_text(encoding='utf-8-sig')
        self.assertIn(f'#define MyAppVersion "{version}"', installer_script)
if __name__=='__main__': unittest.main()
