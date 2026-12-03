import sqlite3
from contextlib import closing
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
import database

class BackupAndAdminSafetyTests(unittest.TestCase):
    def test_backup_is_created_and_integrity_checked(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td); source=base/"academy.sqlite"; backup_dir=base/"backups"
            database.initialize(source)
            with closing(sqlite3.connect(source)) as c:
                c.execute("INSERT INTO customers(customer_name) VALUES('اختبار النسخ')")
                c.commit()
            with patch.object(database,"BACKUP_DIR",backup_dir):
                target=database.create_backup(source)
            self.assertTrue(target.exists())
            with closing(sqlite3.connect(target)) as c:
                self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
                self.assertEqual(c.execute("SELECT customer_name FROM customers").fetchone()[0],"اختبار النسخ")
            self.assertFalse(target.with_suffix(".sqlite.tmp").exists())

    def test_repeated_backups_have_unique_names(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td); source=base/"academy.sqlite"; backup_dir=base/"backups"
            database.initialize(source)
            with patch.object(database,"BACKUP_DIR",backup_dir):
                first=database.create_backup(source); second=database.create_backup(source)
            self.assertNotEqual(first,second)
            self.assertTrue(first.exists() and second.exists())

    def test_backup_source_remains_unchanged(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td); source=base/"academy.sqlite"; backup_dir=base/"backups"
            database.initialize(source)
            before=source.stat().st_size
            with patch.object(database,"BACKUP_DIR",backup_dir):
                database.create_backup(source)
            self.assertEqual(source.stat().st_size,before)

    def test_user_admin_screen_has_admin_only_gate(self):
        app=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
        block=app.split("    def manage_users(self):",1)[1].split("    def new_user_dialog",1)[0]
        self.assertIn('self.user.get("role_code") != "ADMIN"',block)

if __name__=="__main__": unittest.main()
