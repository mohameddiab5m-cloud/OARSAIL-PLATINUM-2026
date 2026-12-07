import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as security

class Stage66CustomerFollowupTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage66.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'stage66_admin','مدير','Stage66#TestPass')
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage66_admin'").fetchone()[0]
    def tearDown(self): self.tmp.cleanup()

    def test_visit_history_stores_date_activity_and_group_size(self):
        cid=db.add_customer({'customer_name':'عميل متابعة','phone':'01000000001','segment_code':'KAYAK'},user_id=self.user,path=self.path)
        vid=db.record_customer_visit(cid,'2026-11-14','KAYAKING',4,self.user,path=self.path)
        history=db.customer_activity_history(cid,self.path)
        self.assertEqual(history['visits'][0]['visit_id'],vid)
        self.assertEqual(history['visits'][0]['visit_date'],'2026-11-14')
        self.assertEqual(history['visits'][0]['party_size'],4)
        self.assertEqual(history['visits'][0]['activity_code'],'KAYAKING')

    def test_new_customer_can_be_created_with_first_visit(self):
        cid=db.add_customer({'customer_name':'عميل جديد','phone':'01000000002','segment_code':'ROWING',
            'visit_date':'2026-11-15','visit_activity':'ROWING','party_size':3},user_id=self.user,path=self.path)
        history=db.customer_activity_history(cid,self.path)
        self.assertEqual(history['visits'][0]['party_size'],3)
        self.assertEqual(history['visits'][0]['activity_code'],'ROWING')

    def test_last_rowing_date_and_group_size_come_from_actual_session(self):
        cid=db.add_customer({'customer_name':'متدرب فعلي','phone':'01000000004','segment_code':'ROWING'},user_id=self.user,path=self.path)
        with db.get_connection(self.path) as c:
            boat=c.execute("INSERT INTO boats(boat_name,boat_type,participant_capacity,status,is_active) VALUES('قارب اختبار','ROWING',4,'AVAILABLE',1)").lastrowid
            captain=c.execute("INSERT INTO captains(captain_name,is_active) VALUES('كابتن اختبار',1)").lastrowid
        db.add_rowing_session({'session_date':'2026-11-13','start_time':'16:00','end_time':'17:00','boat_id':boat,'captain_id':captain,
            'participants':[{'customer_id':cid,'participant_name':'متدرب فعلي'}], 'notes':''},self.user,self.path)
        history=db.customer_activity_history(cid,self.path)
        self.assertEqual(history['last_rowing']['session_date'],'2026-11-13')
        self.assertEqual(history['last_rowing']['participant_count'],1)

    def test_invalid_party_size_is_rejected(self):
        cid=db.add_customer({'customer_name':'عميل','phone':'01000000003'},user_id=self.user,path=self.path)
        with self.assertRaises(ValueError): db.record_customer_visit(cid,'2026-11-15','ROWING',0,self.user,path=self.path)

    def test_ui_prompts_for_party_size_and_exposes_history(self):
        app=(Path(__file__).resolve().parents[1]/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('كم عدد الأفراد في المجموعة (شامل العميل)؟',app)
        self.assertIn('سجل الزيارات والتجديف',app)
        self.assertIn('آخر سيشن تجديف',app)
        self.assertIn('customer_activity_history',app)

    def test_subscription_form_uses_customer_profile_and_plan_details(self):
        app=(Path(__file__).resolve().parents[1]/'src'/'app.py').read_text(encoding='utf-8')
        # The subscription sale is opened for an already-selected customer;
        # do not re-display file codes or phone numbers in this compact form.
        self.assertNotIn('العميل (رقم الملف والموبايل)',app)
        self.assertIn('الخطة',app)
        self.assertIn('المبلغ (اتركه فارغاً لاستخدام سعر الخطة)',app)
        self.assertIn('ملف اشتراكات العميل',app)

if __name__=='__main__': unittest.main()
