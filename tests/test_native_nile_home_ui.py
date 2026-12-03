import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
class NativeNileHomeUITests(unittest.TestCase):
    def test_nile_scene_is_center_panel_asset(self):
        self.assertIn("academy_scenic_panel.png", APP)
        self.assertTrue((ROOT/"assets"/"academy_scenic_panel.png").is_file())
    def test_left_and_right_rails_are_real_action_buttons(self):
        self.assertIn('side_panel(left,"العمليات والتشغيل",left_items)',APP)
        self.assertIn('side_panel(right,"الإدارة المالية والإدارية",right_items)',APP)
        self.assertIn('button_text = rtl_text(label)',APP)
        self.assertIn('OarActionButton(btn,text=button_text',APP)
    def test_trips_button_arabic_label_is_shaped_without_emoji_mixing(self):
        self.assertIn('("إدارة الرحلات","🚣"', APP)
        self.assertIn('button_text = rtl_text(label)', APP)
        self.assertIn('("الأنشطة والبرامج","◇"', APP)
    def test_central_image_resizes_with_window(self):
        self.assertIn('center.bind("<Configure>",self._queue_nile_resize,add="+")',APP)
        self.assertIn('def _render_nile_home_image(self):',APP)
    def test_backup_button_calls_backup_manager(self):
        self.assertIn('("نسخ احتياطي","▤",self.backup_manager)',APP)
    def test_arabic_rendering_support_is_declared(self):
        self.assertIn('import arabic_reshaper',APP)
        req=(ROOT/"requirements-runtime.txt").read_text(encoding="utf-8")
        self.assertIn("arabic-reshaper",req)
        self.assertIn("python-bidi",req)
if __name__=="__main__": unittest.main(verbosity=2)
