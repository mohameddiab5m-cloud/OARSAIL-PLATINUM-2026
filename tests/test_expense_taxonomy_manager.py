import os
import tempfile
import unittest
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


class ExpenseTaxonomyManagerTests(unittest.TestCase):
    def setUp(self):
        fd,self.path=tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        db.initialize(self.path)

    def tearDown(self):
        if os.path.exists(self.path):
            os.remove(self.path)

    def test_main_and_subcategory_codes_are_generated_and_listed(self):
        main_id=db.save_expense_main_category("مستلزمات تشغيل إضافية",path=self.path)
        sub_id=db.save_expense_subcategory(main_id,"بنزين اللنش","5200",path=self.path)
        rows=db.list_expense_taxonomy(path=self.path)
        row=next(r for r in rows if r["sub_category_id"]==sub_id)
        self.assertGreater(main_id,13)
        self.assertGreater(sub_id,68)
        self.assertEqual(row["main_category_name"],"مستلزمات تشغيل إضافية")
        self.assertEqual(row["sub_category_name"],"بنزين اللنش")
        self.assertEqual(row["account_code"],"5200")

    def test_invalid_expense_account_is_rejected(self):
        main_id=db.save_expense_main_category("اختبار",path=self.path)
        with self.assertRaises(ValueError):
            db.save_expense_subcategory(main_id,"بند غير صحيح","101",path=self.path)

    def test_deactivation_preserves_category_record(self):
        main_id=db.save_expense_main_category("اختبار إيقاف",path=self.path)
        db.set_expense_taxonomy_active("MAIN",main_id,False,path=self.path)
        row=next(r for r in db.list_expense_taxonomy(path=self.path) if r["main_category_id"]==main_id)
        self.assertEqual(row["main_active"],0)


if __name__=="__main__":
    unittest.main()
