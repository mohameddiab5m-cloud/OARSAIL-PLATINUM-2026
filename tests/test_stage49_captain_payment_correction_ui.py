from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
class Stage49CaptainCorrectionUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
    def test_captain_payment_workspace_exposes_safe_correction_and_reversal_cancel(self):
        block=self.source[self.source.index('elif kind=="captains_pay":'):self.source.index('elif kind=="transfers":')]
        self.assertIn('تصحيح بيانات الأجر المحدد',block)
        self.assertIn('إلغاء صرف الأجر المحدد بقيد عكسي',block)
        self.assertIn('def correct_selected_captain_payment(',self.source)
    def test_correction_routes_through_atomic_accounting_service(self):
        block=self.source[self.source.index('    def correct_selected_captain_payment('):self.source.index('    def correct_selected_subscription_sale(')]
        self.assertIn('db.correct_captain_payment(payment_id,changes',block)
        self.assertIn('"payment_account_code":"101"',block)
        self.assertIn("result['reversal_journal_ids'][0]",block)
        self.assertIn("result['replacement_journal_ids'][0]",block)
    def test_cancellation_routes_through_audited_reversal_service(self):
        self.assertIn('db.cancel_captain_payment(payment_id',self.source)
        self.assertIn('إلغاء صرف الأجر المحدد بقيد عكسي',self.source)
if __name__=='__main__': unittest.main()
