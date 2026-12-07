import sqlite3
import tempfile
import unittest
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class BoatActivationMigrationTests(unittest.TestCase):
    def test_initialize_migrates_existing_boat_table(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'legacy.sqlite'
            con = sqlite3.connect(path)
            con.execute('CREATE TABLE boats (boat_id INTEGER PRIMARY KEY, boat_name TEXT NOT NULL)')
            con.execute("INSERT INTO boats(boat_name) VALUES ('كاياك قديم')")
            con.commit(); con.close()
            db.initialize(path)
            with db.get_connection(path) as con:
                cols = {r[1] for r in con.execute('PRAGMA table_info(boats)')}
                self.assertIn('is_active', cols)
                self.assertEqual(con.execute('SELECT is_active FROM boats WHERE boat_id=1').fetchone()[0], 1)
    def test_fresh_database_has_active_flag(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'fresh.sqlite'
            db.initialize(path)
            with db.get_connection(path) as con:
                self.assertIn('is_active', {r[1] for r in con.execute('PRAGMA table_info(boats)')})

if __name__ == '__main__': unittest.main()
