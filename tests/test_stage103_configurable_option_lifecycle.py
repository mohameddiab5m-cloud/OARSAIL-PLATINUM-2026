import os
import tempfile
import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage103ConfigurableOptionLifecycleTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix='.sqlite')
        os.close(fd)
        db.initialize(self.path)

    def tearDown(self):
        if os.path.exists(self.path):
            os.remove(self.path)

    def test_duplicate_item_is_rejected_without_modifying_existing(self):
        first = db.save_configurable_option('طرق الدفع', 'نقدي', path=self.path, user_id=7)
        with self.assertRaisesRegex(ValueError, 'موجود بالفعل'):
            db.save_configurable_option('طرق الدفع', 'نقدي', path=self.path, user_id=7)
        rows = db.list_configurable_options('طرق الدفع', path=self.path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['option_id'], first)

    def test_edit_is_audited_and_preserves_identity(self):
        item_id = db.save_configurable_option('طرق الدفع', 'نقدي', path=self.path, user_id=7)
        returned = db.save_configurable_option('طرق الدفع', 'كاش', option_id=item_id, path=self.path, user_id=7)
        self.assertEqual(returned, item_id)
        with db.get_connection(self.path) as c:
            log = c.execute("SELECT action,object_type,object_id,user_id FROM audit_log ORDER BY audit_id DESC LIMIT 1").fetchone()
        self.assertEqual(tuple(log), ('UPDATE', 'configurable_options', item_id, 7))

    def test_deactivate_and_reactivate_are_audited(self):
        item_id = db.save_configurable_option('أنواع الحجز', 'أفراد', path=self.path, user_id=9)
        db.deactivate_configurable_option(item_id, path=self.path, user_id=9)
        self.assertEqual(db.list_configurable_options('أنواع الحجز', path=self.path)[0]['is_active'], 0)
        db.reactivate_configurable_option(item_id, path=self.path, user_id=9)
        self.assertEqual(db.list_configurable_options('أنواع الحجز', path=self.path)[0]['is_active'], 1)
        with db.get_connection(self.path) as c:
            actions = [r[0] for r in c.execute("SELECT action FROM audit_log WHERE object_type='configurable_options' ORDER BY audit_id")]
        self.assertEqual(actions, ['CREATE', 'DEACTIVATE', 'REACTIVATE'])

    def test_missing_item_cannot_be_reactivated(self):
        with self.assertRaisesRegex(ValueError, 'غير موجود'):
            db.reactivate_configurable_option(999, path=self.path)

if __name__ == '__main__':
    unittest.main()
