from pathlib import Path
import unittest

APP = Path(__file__).resolve().parents[1] / "src" / "app.py"

class LoginCreditTests(unittest.TestCase):
    def test_login_screen_contains_design_credit(self):
        source = APP.read_text(encoding="utf-8")
        self.assertIn("إعداد وتصميم البرنامج: محمد دياب", source)
        self.assertIn("01002306665", source)
        self.assertIn("01108018138", source)

    def test_credit_is_inside_login_method(self):
        source = APP.read_text(encoding="utf-8")
        login = source.split("    def login(self):", 1)[1].split("    def create_first_admin(self):", 1)[0]
        self.assertIn("إعداد وتصميم البرنامج: محمد دياب", login)
        self.assertIn("rtl_text(", login)

if __name__ == "__main__":
    unittest.main()
