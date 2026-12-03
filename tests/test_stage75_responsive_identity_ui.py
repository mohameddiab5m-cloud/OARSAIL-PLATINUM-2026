import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
class Stage75ResponsiveIdentityUITests(unittest.TestCase):
    def test_window_starts_within_available_display(self):
        self.assertIn('screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()', APP)
        self.assertIn('self.geometry(f"{start_w}x{start_h}")', APP)
    def test_home_has_two_real_navigation_rails(self):
        self.assertIn('side_panel(left,"العمليات والتشغيل",left_items)', APP)
        self.assertIn('side_panel(right,"الإدارة المالية والإدارية",right_items)', APP)
        self.assertIn('button_text = rtl_text(label)', APP)
        self.assertIn('OarActionButton(btn,text=button_text,command=command', APP)
    def test_approved_nile_scene_is_center_panel_and_responsive(self):
        self.assertIn('academy_scenic_panel.png', APP)
        self.assertIn('self._nile_original=Image.open(scenic_path).convert("RGB")', APP)
        self.assertIn('center.bind("<Configure>",self._queue_nile_resize,add="+")', APP)
        self.assertTrue((ROOT/'assets'/'academy_scenic_panel.png').is_file())
    def test_footer_contains_user_and_date_time(self):
        self.assertIn('المستخدم: {username}', APP)
        self.assertIn('datetime.now().strftime("%d-%m-%Y   %I:%M %p")', APP)
    def test_navigation_buttons_route_to_existing_workspace_pages(self):
        for route in ('"reservations"','"customers"','"activities"','"captains"','"boats"','"revenues"','"expenses"','"journal"','"reports"','"equipment"','"settings"'):
            self.assertIn(route, APP)
if __name__=='__main__': unittest.main(verbosity=2)
