import unittest
from pathlib import Path

class Stage105MasterRecordUIWiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source=(Path(__file__).resolve().parents[1]/"src"/"app.py").read_text(encoding="utf-8")

    def test_captains_have_edit_and_archive_restore_actions(self):
        self.assertIn('("تعديل المحدد",lambda:self.edit_selected_master_record("captains"))',self.source)
        self.assertIn('lambda:self.toggle_selected_master_record("captains")',self.source)

    def test_boats_have_edit_and_archive_restore_actions(self):
        self.assertIn('lambda:self.edit_selected_master_record("boats")',self.source)
        self.assertIn('lambda:self.toggle_selected_master_record("boats")',self.source)

    def test_suppliers_list_includes_inactive_and_has_management_actions(self):
        self.assertIn('db.list_suppliers(active_only=False)',self.source)
        self.assertIn('lambda:self.edit_selected_master_record("suppliers")',self.source)
        self.assertIn('lambda:self.toggle_selected_master_record("suppliers")',self.source)

    def test_master_edit_does_not_require_user_reason_and_uses_allow_list(self):
        self.assertNotIn('سبب التعديل مطلوب لتوثيق التغيير.',self.source)
        self.assertIn('db.update_master_record(kind,rid,data,self.user["user_id"])',self.source)

    def test_archive_restore_confirms_history_is_preserved(self):
        self.assertIn('لن يتم حذف أي بيانات أو حركات مرتبطة.',self.source)
        self.assertIn('db.set_master_record_active(kind,rid,new_active,self.user["user_id"])',self.source)

if __name__=="__main__": unittest.main()
