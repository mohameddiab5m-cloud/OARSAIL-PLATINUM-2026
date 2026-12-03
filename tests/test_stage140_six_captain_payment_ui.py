import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class Stage140SixCaptainPaymentUITests(unittest.TestCase):
    def test_revenue_save_action_is_pinned_to_workspace_bottom(self):
        source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        self.assertIn('actionbar.pack(fill="x",padx=8,pady=(2,6))', source)
        self.assertIn('daily_box.grid(row=0, column=0, sticky="nsew"', source)
        self.assertIn('text="حفظ الإيراد"', source)

    def test_captain_payment_form_has_six_rows_and_one_save_action(self):
        source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        start = source.index('    def add_captain_payment(self):')
        end = source.index('    def add_transfer(self):', start)
        section = source[start:end]
        self.assertIn('for idx in range(6):', section)
        self.assertIn('text="حفظ صرف الكباتن"', section)
        self.assertIn('نقدي فقط', section)
        self.assertIn('payment_account_code":"101"', section)
        self.assertIn('db.add_captain_payment', section)
        self.assertIn('لا يمكن تسجيله مرتين', section)

if __name__ == "__main__":
    unittest.main()
