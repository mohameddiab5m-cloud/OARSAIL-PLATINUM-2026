import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
DB=(ROOT/"src"/"database.py").read_text(encoding="utf-8")


class ExpenseTaxonomyUIWiringTests(unittest.TestCase):
    def test_expense_workspace_exposes_taxonomy_manager(self):
        self.assertIn('("إدارة دليل المصروفات",self.manage_expense_taxonomy)',APP)
        self.assertIn("def manage_expense_taxonomy(self):",APP)

    def test_taxonomy_manager_supports_generated_main_and_sub_ids(self):
        self.assertIn("db.save_expense_main_category(v[\"name\"])",APP)
        self.assertIn("db.save_expense_subcategory(main_map[v[\"main\"]]",APP)
        self.assertIn("def save_expense_main_category(",DB)
        self.assertIn("def save_expense_subcategory(",DB)
        self.assertIn("def set_expense_taxonomy_active(",DB)


if __name__=="__main__":
    unittest.main()
