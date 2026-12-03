from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class Stage76ReportsCenterTests(unittest.TestCase):
    def test_reports_center_exposes_five_report_views(self):
        app = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
        for label in ('التقرير الشامل', 'التقارير المالية', 'تقارير الأنشطة',
                      'تقارير الكباتن والمراكب', 'التقارير الإدارية والرقابية'):
            self.assertIn(label, app)
        self.assertIn('section_categories', app)
        self.assertIn('selected_scope', app)

    def test_release_folder_is_created_before_build_steps(self):
        script = (ROOT / 'build_windows.bat').read_text(encoding='utf-8-sig')
        self.assertIn('if not exist "release\\" md "release"', script)
        self.assertLess(script.index('md "release"'), script.index('where py'))
        self.assertIn('release\\OARSAIL_PLATINUM_2026_Setup.exe', script)

    def test_version_matches_installer(self):
        version = (ROOT / 'VERSION.txt').read_text(encoding='utf-8').strip()
        installer = (ROOT / 'installer' / 'OarSailPro.iss').read_text(encoding='utf-8-sig')
        self.assertRegex(version, r'^71\.\d+\.\d+$')
        self.assertIn(f'#define MyAppVersion "{version}"', installer)

if __name__ == '__main__':
    unittest.main()
