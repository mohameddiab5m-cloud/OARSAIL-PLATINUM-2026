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

    def test_report_separates_daily_kayak_and_monthly_rowing(self):
        start=APP.index("def show_captain_wage_balances(self):")
        end=APP.index("def add_captain_payment(self):",start)
        block=APP[start:end]
        self.assertIn("KAYAK_DAILY",block)
        self.assertIn("ROWING_MONTHLY",block)
        self.assertIn("captain_payments",block)
        self.assertIn("المبلغ المصروف نقدًا",block)
        self.assertNotIn("remaining",block)

    def test_captain_payments_remain_cash_only(self):
        start=APP.index("def add_captain_payment(self):")
        end=APP.index("def add_transfer(self):",start)
        block=APP[start:end]
        self.assertIn('"payment_account_code":"101"',block)
        self.assertIn("نقدي فقط",block)

if __name__=="__main__": unittest.main()
