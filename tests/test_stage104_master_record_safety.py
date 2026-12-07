import os, tempfile, unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage104MasterRecordSafetyTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix='.sqlite'); os.close(fd)
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            cur=c.execute("INSERT INTO captains(captain_name,phone) VALUES('كابتن تجريبي','0100')")
            self.captain_id=cur.lastrowid
        self.boat_id=db.add_boat({'boat_name':'قارب تجريبي','boat_type':'KAYAK','participant_capacity':2},path=self.path)
        self.supplier_id=db.add_supplier({'supplier_name':'مورد تجريبي'},user_id=None,path=self.path)
    def tearDown(self):
        if os.path.exists(self.path): os.remove(self.path)
    def test_boat_edit_validates_capacity_and_audits(self):
        db.update_master_record('boats',self.boat_id,{'boat_name':'قارب معدل','participant_capacity':'3'},7,self.path)
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT boat_name,participant_capacity FROM boats WHERE boat_id=?',(self.boat_id,)).fetchone()
            log=c.execute("SELECT action,object_type,object_id FROM audit_log ORDER BY audit_id DESC LIMIT 1").fetchone()
        self.assertEqual(tuple(row),('قارب معدل',3)); self.assertEqual(tuple(log),('UPDATE','boats',self.boat_id))
        for bad in ('0','-1','2.5','abc'):
            with self.assertRaises(ValueError): db.update_master_record('boats',self.boat_id,{'participant_capacity':bad},7,self.path)
    def test_boat_archive_and_restore_does_not_delete(self):
        db.set_master_record_active('boats',self.boat_id,False,7,self.path)
        with db.get_connection(self.path) as c:
            inactive=c.execute('SELECT status,is_active FROM boats WHERE boat_id=?',(self.boat_id,)).fetchone()
        self.assertEqual(tuple(inactive),('INACTIVE',0))
        db.set_master_record_active('boats',self.boat_id,True,7,self.path)
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT status,is_active FROM boats WHERE boat_id=?',(self.boat_id,)).fetchone()
        self.assertEqual(tuple(row),('AVAILABLE',1))
    def test_captain_archive_and_restore_preserves_row(self):
        db.set_master_record_active('captains',self.captain_id,False,7,self.path)
        db.set_master_record_active('captains',self.captain_id,True,7,self.path)
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT captain_name,is_active FROM captains WHERE captain_id=?',(self.captain_id,)).fetchone()
        self.assertEqual(tuple(row),('كابتن تجريبي',1))
    def test_supplier_edit_and_archive_preserve_row(self):
        db.update_master_record('suppliers',self.supplier_id,{'supplier_name':'مورد معدل','phone':'0123'},7,self.path)
        db.set_master_record_active('suppliers',self.supplier_id,False,7,self.path)
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT supplier_name,phone,is_active FROM suppliers WHERE supplier_id=?',(self.supplier_id,)).fetchone()
        self.assertEqual(tuple(row),('مورد معدل','0123',0))
    def test_rejects_unsupported_tables_and_fields(self):
        with self.assertRaises(ValueError): db.update_master_record('journal_entries',1,{'amount':2},7,self.path)
        with self.assertRaises(ValueError): db.update_master_record('boats',self.boat_id,{'captain_wage':100},7,self.path)
        with self.assertRaises(ValueError): db.set_master_record_active('customers',1,False,7,self.path)

if __name__=='__main__': unittest.main()
