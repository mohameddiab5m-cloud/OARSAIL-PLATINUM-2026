import os, tempfile, unittest, sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
APP=(ROOT/"src"/"app.py").read_text(encoding="utf-8")

class Stage152SafeDeletionTests(unittest.TestCase):
    def setUp(self):
        fd,self.path=tempfile.mkstemp(suffix=".sqlite"); os.close(fd)
        db.initialize(self.path)
    def tearDown(self):
        if os.path.exists(self.path): os.remove(self.path)

    def test_database_rejects_unsupported_financial_source_deletion(self):
        for kind in ("SUBSCRIPTION","CAPTAIN_PAYMENT","COLLECTION","TRANSFER","REFUND"):
            with self.subTest(kind=kind):
                with self.assertRaises(ValueError):
                    db.delete_financial_source(kind,1,1,path=self.path)

    def test_ui_blocks_unsupported_types_before_calling_database(self):
        start=APP.index("def delete_selected_record(self, source_type):")
        end=APP.index("def list_tab(self,parent,kind):",start)
        block=APP[start:end]
        self.assertIn('supported={"REVENUE","EXPENSE"}',block)
        self.assertIn("if source_type not in supported:",block)
        self.assertIn("استخدم مسار التصحيح أو التسوية المعتمد",block)

    def test_delete_confirmation_explains_backup_and_restrictions(self):
        start=APP.index("def delete_selected_record(self, source_type):")
        end=APP.index("def list_tab(self,parent,kind):",start)
        block=APP[start:end]
        self.assertIn("سيُنشئ النظام نسخة احتياطية قبل الحذف",block)
        self.assertIn("result.get('backup_path','')",block)

if __name__=="__main__": unittest.main()
