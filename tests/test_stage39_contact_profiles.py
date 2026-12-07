import sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class ContactProfilesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'profiles.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('admin39','مدير','s','h','admin')")
            self.uid=c.execute("SELECT user_id FROM users WHERE username='admin39'").fetchone()[0]
    def tearDown(self): self.tmp.cleanup()
    def test_customer_default_is_not_opted_in(self):
        cid=db.add_customer({'customer_name':'عميل تجريبي','phone':'01000000000'},self.path)
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT whatsapp_opt_in,whatsapp_opt_in_at FROM customers WHERE customer_id=?',(cid,)).fetchone()
        self.assertEqual(row['whatsapp_opt_in'],0); self.assertIsNone(row['whatsapp_opt_in_at'])
    def test_customer_opt_in_and_profile_edit_are_audited(self):
        cid=db.add_customer({'customer_name':'عميل','phone':'010','whatsapp_opt_in':True},self.path,self.uid)
        db.update_contact_profile('customers',cid,{'phone':'011','email':'a@example.test','whatsapp_opt_in':True},self.uid,self.path)
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT phone,email,whatsapp_opt_in,whatsapp_opt_in_at FROM customers WHERE customer_id=?',(cid,)).fetchone()
            logs=c.execute("SELECT COUNT(*) FROM audit_log WHERE object_type='customers' AND object_id=?",(cid,)).fetchone()[0]
        self.assertEqual((row['phone'],row['email'],row['whatsapp_opt_in']),('011','a@example.test',1))
        self.assertTrue(row['whatsapp_opt_in_at']); self.assertGreaterEqual(logs,3)
    def test_captain_opt_out_clears_consent_timestamp(self):
        with db.get_connection(self.path) as c:
            cur=c.execute("INSERT INTO captains(captain_name,phone,whatsapp_opt_in,whatsapp_opt_in_at) VALUES('كابتن','010',1,CURRENT_TIMESTAMP)")
            cap=cur.lastrowid
        db.update_contact_profile('captains',cap,{'whatsapp_opt_in':False},self.uid,self.path)
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT whatsapp_opt_in,whatsapp_opt_in_at FROM captains WHERE captain_id=?',(cap,)).fetchone()
        self.assertEqual(row['whatsapp_opt_in'],0); self.assertIsNone(row['whatsapp_opt_in_at'])
    def test_unknown_profile_kind_rejected(self):
        with self.assertRaises(ValueError): db.update_contact_profile('revenues',1,{'phone':'x'},self.uid,self.path)
    def test_ui_exposes_contact_and_consent_fields(self):
        source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('موافقة استقبال رسائل واتساب',source)
        self.assertIn('تعديل الملف المحدد',source)

if __name__=='__main__': unittest.main()
