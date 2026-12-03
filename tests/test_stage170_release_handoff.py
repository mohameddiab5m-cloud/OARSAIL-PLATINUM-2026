from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class Stage170ReleaseHandoffTests(unittest.TestCase):
    def test_windows_runner_checks_os_and_logs_build(self):
        runner = (ROOT / 'RUN_FINAL_WINDOWS_RELEASE.bat').read_text(encoding='utf-8')
        self.assertIn('Win32_OperatingSystem', runner)
        self.assertIn('release\\WINDOWS_BUILD_LOG.txt', runner)
        self.assertIn('call build_windows.bat', runner)
        self.assertIn('OARSAIL_PLATINUM_2026_Setup.exe', runner)
        self.assertIn('SHA256SUMS.txt', runner)

    def test_windows_build_guide_matches_real_artifact_name(self):
        guide = (ROOT / 'BUILD_WINDOWS_11_AR.txt').read_text(encoding='utf-8')
        self.assertIn('RUN_FINAL_WINDOWS_RELEASE.bat', guide)
        self.assertIn('OARSAIL_PLATINUM_2026_Setup.exe', guide)
        self.assertNotIn('OarSailPro_Setup.exe', guide)

    def test_acceptance_requires_separate_test_database_and_data_preservation(self):
        checklist = (ROOT / 'docs' / 'WINDOWS_ACCEPTANCE_CHECKLIST_AR.md').read_text(encoding='utf-8')
        self.assertIn('قاعدة اختبار فقط', checklist)
        self.assertIn('%LOCALAPPDATA%', checklist)
        self.assertIn('إزالة البرنامج', checklist)

if __name__ == '__main__':
    unittest.main()
