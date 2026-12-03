from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class UserGuideAndBrandingTests(unittest.TestCase):
    def test_arabic_user_guide_exists_and_covers_core_workflows(self):
        guide = ROOT / 'docs' / 'USER_GUIDE_AR.md'
        self.assertTrue(guide.is_file())
        content = guide.read_text(encoding='utf-8')
        for topic in ('تسجيل الدخول', 'الحجوزات', 'الإيرادات والمصروفات', 'النسخ الاحتياطي', 'الأصول الثابتة'):
            self.assertIn(topic, content)

    def test_help_menu_opens_embedded_user_guide(self):
        source = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
        self.assertIn('("مساعدة",self.show_user_guide)', source)
        self.assertIn('def show_user_guide(self):', source)
        self.assertIn('resource_path("docs", "USER_GUIDE_AR.md")', source)

    def test_branding_save_refreshes_dashboard(self):
        source = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
        self.assertIn('self.save_branding(values); win.destroy(); self.dashboard()', source)

    def test_build_bundles_docs_for_help_menu(self):
        build = (ROOT / 'build_windows.bat').read_text(encoding='utf-8')
        self.assertIn('--add-data "docs;docs"', build)

if __name__ == '__main__':
    unittest.main()
