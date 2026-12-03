from pathlib import Path
import sqlite3
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
DB_SOURCE = (ROOT / "src" / "database.py").read_text(encoding="utf-8")

class CreditAgricoleAccountLabelTests(unittest.TestCase):
    def test_revenue_allocation_shows_academy_bank_not_nbe(self):
        self.assertIn("102 - بنك كريدي أجريكول مصر | حساب الأكاديمية: 11018180253912", APP)
        self.assertNotIn("102 - البنك الأهلي", APP)

    def test_account_102_seed_name_is_credit_agricole(self):
        self.assertIn('("102","بنك كريدي أجريكول مصر","ASSET")', DB_SOURCE)
        con = sqlite3.connect(ROOT / "seed" / "OarSailPro.sqlite")
        try:
            row = con.execute("SELECT account_name FROM accounts WHERE account_code='102'").fetchone()
            self.assertEqual(row[0], "بنك كريدي أجريكول مصر")
        finally:
            con.close()

if __name__ == "__main__":
    unittest.main()
