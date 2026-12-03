import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class Stage41SystemMonitorTests(unittest.TestCase):
    def test_monitor_method_exists(self):
        source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        tree=ast.parse(source)
        methods={n.name for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
        self.assertIn('system_monitor',methods)

    def test_monitor_is_added_to_settings(self):
        source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('"مركز مراقبة النظام",self.system_monitor',source)

    def test_read_only_integrity_check(self):
        source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        start=source.index('    def system_monitor(self):')
        end=source.index('    def audit_center(self):',start)
        body=source[start:end]
        self.assertIn('PRAGMA integrity_check',body)
        self.assertIn('db.list_backups()',body)
        self.assertIn('db.list_accounting_periods()',body)
        self.assertNotIn('UPDATE ',body)
        self.assertNotIn('DELETE ',body)

if __name__=='__main__': unittest.main()
