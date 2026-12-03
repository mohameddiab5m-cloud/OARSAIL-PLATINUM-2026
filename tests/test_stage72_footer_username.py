from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class FooterUsernameTests(unittest.TestCase):
    def test_username_is_shown_at_lower_left(self):
        source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        self.assertIn('username=self.user.get("username") or self.user.get("full_name","")', source)
        self.assertIn('text=rtl_text(f"المستخدم: {username}  |  {role}")', source)
        self.assertIn('.pack(side="right",padx=12)', source)
        self.assertIn('font=("Segoe UI",9,"bold")', source)

    def test_installer_and_source_versions_match(self):
        version = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
        installer = (ROOT / "installer" / "OarSailPro.iss").read_text(encoding="utf-8-sig")
        self.assertRegex(version, r"^71\.\d+\.\d+$")
        self.assertIn(f'#define MyAppVersion "{version}"', installer)

if __name__ == "__main__":
    unittest.main()
