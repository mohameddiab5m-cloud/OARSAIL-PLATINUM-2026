import sys, tempfile, unittest, hashlib
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage61ExternalBackupTests(unittest.TestCase):
    def test_external_backup_copy_is_verified_and_byte_identical(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); source_db=root/'live.sqlite'; db.initialize(source_db)
            with patch.object(db,'BACKUP_DIR',root/'internal'):
                backup=db.create_backup(source_db)
            result=db.export_verified_backup(backup,root/'usb'/'OarSailPro_Copy.sqlite')
            self.assertTrue(result['path'].exists())
            self.assertEqual(db.verify_backup(result['path'])['integrity'],'ok')
            self.assertEqual(hashlib.sha256(backup.read_bytes()).hexdigest(),result['sha256'])
            self.assertEqual(backup.read_bytes(),result['path'].read_bytes())

    def test_external_backup_does_not_overwrite_existing_file(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); source_db=root/'live.sqlite'; db.initialize(source_db)
            with patch.object(db,'BACKUP_DIR',root/'internal'):
                backup=db.create_backup(source_db)
            destination=root/'existing.sqlite'; destination.write_bytes(b'keep-me')
            with self.assertRaises(FileExistsError): db.export_verified_backup(backup,destination)
            self.assertEqual(destination.read_bytes(),b'keep-me')

    def test_external_backup_rejects_source_as_destination(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); source_db=root/'live.sqlite'; db.initialize(source_db)
            with patch.object(db,'BACKUP_DIR',root/'internal'):
                backup=db.create_backup(source_db)
            with self.assertRaisesRegex(ValueError,'مختلفًا'): db.export_verified_backup(backup,backup)

    def test_backup_manager_exposes_external_copy_and_hash(self):
        app=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('حفظ نسخة خارجية',app)
        self.assertIn('فحص النسخة والبصمة',app)
        self.assertIn('export_verified_backup',app)

if __name__=='__main__': unittest.main()
