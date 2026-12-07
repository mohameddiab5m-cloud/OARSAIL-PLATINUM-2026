import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/"src"/"app.py").read_text(encoding="utf-8")

class Stage151CaptainWageBalanceTests(unittest.TestCase):
    def test_workspace_displays_cash_payments_without_liability_balances(self):
        block=APP[APP.index('elif kind=="captains_pay":'):APP.index('elif kind=="transfers":')]
        self.assertIn('"amount"',block)
        self.assertIn('"payment_date"',block)
        self.assertNotIn('"accrued_amount"',block)
        self.assertNotIn('"remaining_amount"',block)
        self.assertIn('("كشف الأجور المصروفة نقدًا",self.show_captain_wage_balances)',block)

    def test_period_report_combines_kayak_and_rowing_with_captain_statistics(self):
        start=APP.index("def show_captain_wage_balances(self, initial_start=None, initial_end=None):")
        end=APP.index("def add_rowing_monthly_captain_payment",start)
        block=APP[start:end]
        self.assertIn("db.captain_wage_period_summary(d1,d2)",block)
        self.assertIn("إحصاء كل كابتن خلال الفترة",block)
        self.assertIn("الكاياك",block)
        self.assertIn("التجديف",block)
        self.assertIn("إجمالي النشاطين",block)
        self.assertIn("طباعة إحصاء الكباتن",block)

    def test_captain_payments_remain_cash_only(self):
        start=APP.index("def add_captain_payment(self):")
        end=APP.index("def add_transfer(self):",start)
        block=APP[start:end]
        self.assertIn('"payment_account_code":"101"',block)
        self.assertIn("نقدي فقط",block)

if __name__=="__main__": unittest.main()
