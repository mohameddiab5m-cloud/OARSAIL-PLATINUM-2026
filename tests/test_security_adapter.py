import os, sqlite3, tempfile, unittest
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as sec

class SecurityAdapterTests(unittest.TestCase):
    def setUp(self):
        self.path=tempfile.mktemp(suffix='.sqlite')
        db.initialize(self.path)
        self.conn=db.get_connection(self.path)

    def tearDown(self):
        self.conn.close()
        if os.path.exists(self.path): os.remove(self.path)

    def test_no_default_account_and_first_admin_setup(self):
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM users').fetchone()[0],0)
        uid=sec.create_first_admin(self.conn,'owner','Academy Owner','StrongPass#2026')
        self.assertTrue(sec.login(self.conn,'owner','StrongPass#2026'))
        self.assertEqual(self.conn.execute('SELECT role_code FROM users WHERE user_id=?',(uid,)).fetchone()[0],'ADMIN')

    def test_permissions_are_role_specific(self):
        uid=sec.create_first_admin(self.conn,'owner','Academy Owner','StrongPass#2026')
        self.conn.execute("UPDATE users SET role_code='REVENUE' WHERE user_id=?",(uid,))
        self.conn.commit()
        self.assertTrue(sec.allowed(self.conn,uid,'kayak_revenue','create'))
        self.assertFalse(sec.allowed(self.conn,uid,'users','create'))
        self.assertFalse(sec.allowed(self.conn,uid,'expenses','create'))

    def test_audit_log_is_append_only(self):
        uid=sec.create_first_admin(self.conn,'owner','Academy Owner','StrongPass#2026')
        with self.assertRaises(sqlite3.DatabaseError):
            self.conn.execute("UPDATE security_audit SET details='tampered'")

    def test_legacy_default_password_is_retired(self):
        salt,digest=db.make_password('ChangeMe!2026')
        self.conn.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES(?,?,?,?,?)",('admin','Default Admin',salt,digest,'admin'))
        self.conn.commit()
        sec.initialize(self.conn)
        row=self.conn.execute("SELECT is_active FROM users WHERE username='admin'").fetchone()
        self.assertEqual(row[0],0)
        self.assertIsNone(sec.login(self.conn,'admin','ChangeMe!2026'))

if __name__=='__main__': unittest.main(verbosity=2)
