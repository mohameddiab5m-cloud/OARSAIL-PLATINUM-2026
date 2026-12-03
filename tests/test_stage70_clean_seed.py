import sqlite3
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "seed" / "OarSailPro.sqlite"
class RegistrationEditionSeedTests(unittest.TestCase):
    def test_operational_and_financial_tables_are_empty(self):
        with sqlite3.connect(SEED) as con:
            for table in ("revenues", "expenses", "captain_payments", "journal_entries", "journal_lines", "subscription_sales", "reservations", "account_transfers"):
                self.assertEqual(con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0], 0, table)
    def test_master_directories_and_pricing_are_preserved(self):
        with sqlite3.connect(SEED) as con:
            expected = {"customers":274,"captains":19,"boats":18,"accounts":36,"subscription_plans":4}
            for table,count in expected.items():
                self.assertEqual(con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0],count,table)
    def test_seed_integrity(self):
        with sqlite3.connect(SEED) as con:
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(),[])
    def test_runtime_path_keeps_user_data_outside_installation(self):
        source=(ROOT/"src"/"database.py").read_text(encoding="utf-8")
        self.assertIn('Path(sys.executable).resolve().parent',source)
        self.assertIn('LOCALAPPDATA',source)
        self.assertIn('"OarSailPro_CleanStart_2026"',source)
        self.assertIn('OarSailPro',source)
        self.assertNotIn('LEGACY_DB_CANDIDATES',source)
        self.assertNotIn('shutil.copy2(legacy_database, DB_PATH)',source)
        self.assertIn('Clean-start seed database was not found',source)
if __name__=="__main__": unittest.main()
