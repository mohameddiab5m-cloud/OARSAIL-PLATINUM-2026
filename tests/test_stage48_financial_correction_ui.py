from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
class Stage48FinancialCorrectionUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
    def test_financial_workspaces_use_linked_deletion_not_correction_center(self):
        self.assertIn('self.delete_selected_record("REVENUE")',self.source)
        self.assertIn('self.delete_selected_record("EXPENSE")',self.source)
        self.assertNotIn('("مركز التصحيح المالي",',self.source)
    def test_delete_confirmation_explains_linked_posting_removal_without_reversal(self):
        self.assertIn('دون إنشاء قيد عكسي أو بديل',self.source)
        self.assertIn('db.delete_financial_source',self.source)
    def test_financial_correction_history_not_exposed_as_workspace_action(self):
        self.assertNotIn('def financial_corrections_page(',self.source)
        self.assertNotIn('def correct_selected_financial_source(',self.source)
        self.assertNotIn('def show_financial_correction_history(',self.source)
if __name__=='__main__': unittest.main()
