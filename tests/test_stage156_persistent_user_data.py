import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sqlite3
from contextlib import closing
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class PersistentUserDataStage156Tests(unittest.TestCase):
    def test_clean_start_uses_master_seed_and_never_imports_old_profile(self):
        with tempfile.TemporaryDirectory() as td:
            destination=Path(td)/'OarSailPro_CleanStart_2026'/'DATA'/'OarSailPro.sqlite'
            destination.parent.mkdir(parents=True)
            with patch.object(db,'IS_FROZEN',True), patch.object(db,'DB_PATH',destination):
                db._install_seed_database()
            self.assertTrue(destination.is_file())
            with closing(sqlite3.connect(destination)) as con:
                self.assertEqual(con.execute('SELECT COUNT(*) FROM customers').fetchone()[0],274)
                self.assertEqual(con.execute('SELECT COUNT(*) FROM captains').fetchone()[0],19)
                self.assertEqual(con.execute('SELECT COUNT(*) FROM boats').fetchone()[0],18)
                self.assertEqual(con.execute('SELECT COUNT(*) FROM revenues').fetchone()[0],0)
                self.assertEqual(con.execute('SELECT COUNT(*) FROM journal_entries').fetchone()[0],0)

    def test_existing_clean_start_database_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as td:
            destination=Path(td)/'OarSailPro_CleanStart_2026'/'DATA'/'OarSailPro.sqlite'
            destination.parent.mkdir(parents=True); destination.write_bytes(b'current-new-profile')
            with patch.object(db,'IS_FROZEN',True), patch.object(db,'DB_PATH',destination):
                db._install_seed_database()
            self.assertEqual(destination.read_bytes(),b'current-new-profile')

if __name__=='__main__': unittest.main()
