import sys,tempfile,unittest,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import whatsapp_center as wa
class WhatsAppCenterTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'wa.sqlite'; db.initialize(self.path)
  with db.get_connection(self.path) as c:
   c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('waadmin','مدير','s','h','admin')"); self.uid=c.execute("SELECT user_id FROM users WHERE username='waadmin'").fetchone()[0]
 def tearDown(self): self.tmp.cleanup()
 def test_phone_egypt_local_normalized(self): self.assertEqual(wa.normalize_phone('01012345678'),'201012345678')
 def test_phone_invalid_rejected(self):
  with self.assertRaises(ValueError): wa.normalize_phone('123')
 def test_manual_link_contains_encoded_message(self): self.assertIn('wa.me/201012345678?',wa.manual_url('01012345678','أهلا بك'))
 def test_templates_are_arabic_and_named(self): self.assertIn('تأكيد الحجز',wa.TEMPLATES); self.assertIn('{name}',wa.TEMPLATES['تكليف تشغيل'])
 def test_cloud_api_disabled_without_credentials(self):
  old=(os.environ.pop('WHATSAPP_ACCESS_TOKEN',None),os.environ.pop('WHATSAPP_PHONE_NUMBER_ID',None))
  try: self.assertFalse(wa.cloud_configured())
  finally:
   if old[0] is not None: os.environ['WHATSAPP_ACCESS_TOKEN']=old[0]
   if old[1] is not None: os.environ['WHATSAPP_PHONE_NUMBER_ID']=old[1]
 def test_message_history_is_audited(self):
  mid=db.log_whatsapp_message('CUSTOMER',7,'201012345678','رسالة اختبار','MANUAL',self.uid,path=self.path)
  rows=db.whatsapp_message_history(path=self.path)
  self.assertEqual(rows[0]['message_id'],mid); self.assertEqual(rows[0]['status'],'PREPARED')
  with db.get_connection(self.path) as c: self.assertEqual(c.execute("SELECT COUNT(*) FROM audit_log WHERE object_type='whatsapp_messages'").fetchone()[0],1)
 def test_ui_has_whatsapp_center_and_consent_gate(self):
  src=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
  self.assertIn('open_whatsapp_center',src); self.assertIn('لا توجد موافقة واتساب مسجلة',src)
if __name__=='__main__': unittest.main()
