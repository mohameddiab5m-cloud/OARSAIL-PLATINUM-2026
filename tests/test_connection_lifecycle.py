import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class ConnectionLifecycleTests(unittest.TestCase):
    def test_connection_closes_after_successful_context(self):
        with tempfile.TemporaryDirectory() as td:
            con = db.get_connection(Path(td) / 'close.sqlite')
            with con as active:
                active.execute('CREATE TABLE sample(value INTEGER)')
                active.execute('INSERT INTO sample VALUES(1)')
            with self.assertRaises(Exception):
                con.execute('SELECT 1')

    def test_connection_closes_after_failed_context(self):
        with tempfile.TemporaryDirectory() as td:
            con = db.get_connection(Path(td) / 'rollback.sqlite')
            with self.assertRaises(RuntimeError):
                with con as active:
                    active.execute('CREATE TABLE sample(value INTEGER)')
                    raise RuntimeError('rollback test')
            with self.assertRaises(Exception):
                con.execute('SELECT 1')

if __name__ == '__main__':
    unittest.main(verbosity=2)
