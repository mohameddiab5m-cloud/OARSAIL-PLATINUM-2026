import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/"src"/"app.py").read_text(encoding="utf-8")

class Stage381AdminListManagementTests(unittest.TestCase):
    def test_shared_forms_expose_admin_list_manager_button(self):
        self.assertIn('text="إدارة القوائم"', APP)
        self.assertIn('parent.manage_all_lists', APP)

    def test_master_list_hub_exposes_core_managers(self):
        self.assertIn("def manage_all_lists(self):", APP)
        for label in ("دليل المصروفات – رئيسي وفرعي","بنود الإيرادات",
                      "القوائم والبنود القابلة للتخصيص","دليل الحسابات","الأنشطة"):
            self.assertIn(label, APP)

    def test_expense_taxonomy_supports_editing_main_and_sub_items(self):
        self.assertIn("def edit_selected():", APP)
        self.assertIn("main_category_id=main_id", APP)
        self.assertIn("sub_category_id=sub_id", APP)
        self.assertIn('text="تعديل المحدد"', APP)

if __name__=="__main__":
    unittest.main()
