import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/"src"/"app.py").read_text(encoding="utf-8")

class Stage149ExpenseRegisterTests(unittest.TestCase):
    def test_register_shows_activity_and_supplier(self):
        block=APP[APP.index('elif kind=="expenses":'):APP.index('elif kind=="collections":')]
        self.assertIn('("activity_name","النشاط",125)',block)
        self.assertIn('("supplier_name","المورد",140)',block)
        self.assertIn('LEFT JOIN activities a ON a.activity_id=e.activity_id',block)
        self.assertIn('LEFT JOIN suppliers s ON s.supplier_id=e.supplier_id',block)
        self.assertIn("مصروف مشترك / غير موزع",block)

    def test_register_shows_all_payment_channels_and_total(self):
        block=APP[APP.index('elif kind=="expenses":'):APP.index('elif kind=="collections":')]
        for field in ("cash_amount","bank_amount","vodafone_amount","other_bank_amount"):
            self.assertIn(field,block)
        self.assertIn('"amount":expense_total',block)

    def test_expense_date_is_normalized_before_database_save(self):
        block=APP[APP.index('def add_expense(self):'):APP.index('def add_collection(self):')]
        self.assertIn('parse_user_date(v["date"],"تاريخ المصروف").isoformat()',block)

if __name__ == "__main__":
    unittest.main()
