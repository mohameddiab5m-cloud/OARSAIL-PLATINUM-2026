import os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as sec

class RoleMatrixTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = db.get_connection(Path(self.tmp.name) / 'roles.sqlite')
        db.initialize(Path(self.tmp.name) / 'roles.sqlite')
        self.users = {}
        for role in sec.ROLES:
            uid = sec.create_first_admin(self.conn, 'owner_'+role.lower(), 'Test '+role, 'StrongPassword#2026') if role == 'ADMIN' else None
            if role != 'ADMIN':
                salt, digest = sec.hash_password('StrongPassword#2026')
                cur = self.conn.execute('INSERT INTO users(username,full_name,salt,password_hash,role,role_code) VALUES(?,?,?,?,?,?)',
                    ('user_'+role.lower(), 'Test '+role, salt, digest, sec.LEGACY[role], role))
                uid = cur.lastrowid
            self.users[role] = uid
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_every_role_module_action_matches_declared_policy(self):
        for role, uid in self.users.items():
            for module in sec.MODULES:
                for action in sec.ACTIONS:
                    with self.subTest(role=role, module=module, action=action):
                        expected = action in sec.RULES.get(role, {}).get(module, set())
                        self.assertEqual(sec.allowed(self.conn, uid, module, action), expected)

    def test_admin_has_all_registered_permissions_even_if_matrix_row_is_missing(self):
        uid = self.users['ADMIN']
        self.conn.execute("DELETE FROM app_role_permissions WHERE role_code='ADMIN' AND module_code='customers' AND action_code='edit'")
        self.assertTrue(sec.allowed(self.conn, uid, 'customers', 'edit'))
        self.assertTrue(sec.allowed(self.conn, uid, 'users', 'approve'))

    def test_unknown_module_and_action_fail_closed(self):
        uid = self.users['ADMIN']
        self.assertFalse(sec.allowed(self.conn, uid, 'unknown_module', 'view'))
        self.assertFalse(sec.allowed(self.conn, uid, 'reports', 'unknown_action'))

    def test_inactive_user_loses_permissions(self):
        uid = self.users['REVENUE']
        self.conn.execute('UPDATE users SET is_active=0 WHERE user_id=?', (uid,))
        self.assertFalse(sec.allowed(self.conn, uid, 'kayak_revenue', 'create'))

if __name__ == '__main__':
    unittest.main(verbosity=2)
