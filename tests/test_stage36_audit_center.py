import unittest
from pathlib import Path

class Stage36AuditCenterTests(unittest.TestCase):
    def test_audit_center_is_read_only_and_limited(self):
        source=(Path(__file__).resolve().parents[1]/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('def audit_center(self):', source)
        self.assertIn('عرض للقراءة فقط', source)
        self.assertIn('LIMIT 1000', source)
        self.assertIn('مركز مراقبة التعديلات', source)

if __name__ == '__main__': unittest.main()
