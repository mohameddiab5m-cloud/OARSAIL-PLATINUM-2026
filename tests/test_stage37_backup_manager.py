import sqlite3, sys, tempfile, unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import database

class Stage37BackupManagerTests(unittest.TestCase):
    def test_list_and_verify_backup(self):
        with tempfile.TemporaryDirectory() as td:
            src=Path(td)/'db.sqlite'; database.initialize(src)
            with patch.object(database,'BACKUP_DIR',Path(td)/'backups'):
                made=database.create_backup(src)
                self.assertIn(made,database.list_backups())
                self.assertEqual(database.verify_backup(made)['integrity'],'ok')
    def test_restore_is_candidate_only_and_live_unchanged(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); src=root/'live.sqlite'; database.initialize(src)
            with closing(sqlite3.connect(src)) as c:
                c.execute("INSERT INTO customers(customer_name) VALUES('live')"); c.commit()
            with patch.object(database,'BACKUP_DIR',root/'backups'):
                backup=database.create_backup(src)
            with closing(sqlite3.connect(src)) as c:
                c.execute("INSERT INTO customers(customer_name) VALUES('later')"); c.commit()
            candidate,info=database.create_restore_candidate(backup,src)
            self.assertTrue(candidate.exists()); self.assertEqual(info['integrity'],'ok')
            with closing(sqlite3.connect(src)) as c:
                self.assertEqual(c.execute('SELECT COUNT(*) FROM customers').fetchone()[0],2)
            with closing(sqlite3.connect(candidate)) as c:
                self.assertEqual(c.execute('SELECT COUNT(*) FROM customers').fetchone()[0],1)
    def test_prune_keeps_requested_count(self):
        with tempfile.TemporaryDirectory() as td:
            src=Path(td)/'db.sqlite'; database.initialize(src); folder=Path(td)/'backups'
            with patch.object(database,'BACKUP_DIR',folder):
                for _ in range(4): database.create_backup(src)
                removed=database.prune_backups(keep=2)
                self.assertEqual(len(database.list_backups()),2)
                self.assertEqual(len(removed),2)
    def test_ui_has_backup_manager(self):
        source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('def backup_manager(self):',source)
        self.assertIn('تجهيز الاستعادة للمراجعة',source)

if __name__=='__main__': unittest.main()
