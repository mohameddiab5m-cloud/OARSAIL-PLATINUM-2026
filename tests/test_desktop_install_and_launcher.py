from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class DesktopInstallAndLauncherTests(unittest.TestCase):
    def test_source_launcher_uses_windowless_detached_process(self):
        script = (ROOT / 'run_windows.bat').read_text(encoding='utf-8')
        self.assertIn('pythonw.exe', script)
        self.assertIn('start "" /D', script)
        self.assertIn('src\\app.py', script)
        self.assertNotIn('python.exe" src\\app.py', script)

    def test_installer_creates_desktop_shortcut_by_default(self):
        iss = (ROOT / 'installer' / 'OarSailPro.iss').read_text(encoding='utf-8-sig')
        self.assertIn('Name: "{autodesktop}\\OARSAIL PLATINUM 2026 - المتكاملة"', iss)
        self.assertIn('WorkingDir: "{app}"', iss)
        # The desktop shortcut is mandatory, and uses the executable's embedded icon.
        self.assertIn('IconFilename: "{app}\\OARSAIL_PLATINUM_2026_Registration.ico"', iss)
        desktop_line = next(line for line in iss.splitlines() if 'Name: "{autodesktop}\\OARSAIL PLATINUM 2026 - المتكاملة"' in line)
        self.assertNotIn('Tasks:', desktop_line)

    def test_installation_guide_explains_independent_shortcut(self):
        guide = (ROOT / 'docs' / 'INSTALL_AND_DESKTOP_SHORTCUT_AR.md').read_text(encoding='utf-8')
        self.assertIn('OARSAIL_PLATINUM_2026_Setup.exe', guide)
        self.assertIn('أيقونة سطح المكتب', guide)

if __name__ == '__main__':
    unittest.main()
