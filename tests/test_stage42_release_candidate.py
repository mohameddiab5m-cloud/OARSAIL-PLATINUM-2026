from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class Stage42ReleaseCandidateTests(unittest.TestCase):
    def test_version_is_consistent(self):
        version=(ROOT/'VERSION.txt').read_text(encoding='utf-8').strip()
        installer=(ROOT/'installer'/'OarSailPro.iss').read_text(encoding='utf-8')
        self.assertRegex(version, r'^71\.\d+\.\d+$')
        self.assertIn(f'#define MyAppVersion "{version}"', installer)

    def test_windows_handoff_warns_seed_is_not_access_migration(self):
        guide=(ROOT/'BUILD_WINDOWS_11_AR.txt').read_text(encoding='utf-8')
        self.assertIn('قاعدة بيانات البرنامج SQLite', guide)
        self.assertIn('وليست Microsoft Access', guide)
        self.assertIn('WINDOWS_ACCEPTANCE_CHECKLIST_AR.md', guide)
        self.assertIn('لا تستورد قاعدة seed فوق قاعدة تشغيل قائمة', guide)
        self.assertIn('لا تستبدل أو تحذف مجلد بيانات المستخدم', guide)

    def test_installer_keeps_user_database_outside_program_folder(self):
        installer=(ROOT/'installer'/'OarSailPro.iss').read_text(encoding='utf-8')
        self.assertNotIn('seed\\OarSailPro.sqlite', installer)
        self.assertIn('ArchitecturesAllowed=x64', installer)

if __name__ == '__main__':
    unittest.main()
