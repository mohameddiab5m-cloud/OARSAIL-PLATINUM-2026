import os
import tempfile
import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class ConfigurableOptionsTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix='.sqlite')
        os.close(fd)
        db.initialize(self.path)
    def tearDown(self):
        if os.path.exists(self.path): os.remove(self.path)
    def test_add_edit_deactivate_without_delete(self):
        db.save_configurable_option('التحويلات', 'تحويل عهدة', path=self.path)
        row = db.list_configurable_options('التحويلات', path=self.path)[0]
        self.assertEqual(row['option_value'], 'تحويل عهدة')
        db.save_configurable_option('التحويلات', 'تحويل بين الحسابات', option_id=row['option_id'], path=self.path)
        db.deactivate_configurable_option(row['option_id'], path=self.path)
        saved = db.list_configurable_options('التحويلات', path=self.path)[0]
        self.assertEqual(saved['option_value'], 'تحويل بين الحسابات')
        self.assertEqual(saved['is_active'], 0)
    def test_blank_values_rejected(self):
        with self.assertRaises(ValueError):
            db.save_configurable_option('التحويلات', '  ', path=self.path)

if __name__ == '__main__': unittest.main()
