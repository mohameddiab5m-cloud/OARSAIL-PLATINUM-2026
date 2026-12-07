import os, tempfile, unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage106CustomerSegmentManagementTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix='.sqlite'); os.close(fd)
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('stage106','مستخدم اختبار','s','h','admin')")
            self.user_id=c.execute("SELECT user_id FROM users WHERE username='stage106'").fetchone()[0]
        self.customer_id=db.add_customer({'customer_name':'عميل المرحلة 106','phone':'01000000000'},path=self.path,user_id=self.user_id)
    def tearDown(self):
        if os.path.exists(self.path): os.remove(self.path)
    def test_manual_segment_can_be_set_to_kayak_and_rowing(self):
        result=db.set_customer_manual_segments(self.customer_id,['KAYAK','ROWING'],self.user_id,self.path)
        self.assertEqual(result['manual_segments'],['KAYAK','ROWING'])
        self.assertEqual(result['effective_segments'],['KAYAK','ROWING'])
    def test_manual_segment_change_does_not_remove_visit_derived_segment(self):
        db.record_customer_visit(self.customer_id,'2026-11-20','ROWING',1,self.user_id,path=self.path)
        result=db.set_customer_manual_segments(self.customer_id,['KAYAK'],self.user_id,self.path)
        self.assertEqual(result['manual_segments'],['KAYAK'])
        self.assertEqual(result['effective_segments'],['KAYAK','ROWING'])
    def test_clear_manual_segments_preserves_automatically_assigned_segment(self):
        db.record_customer_visit(self.customer_id,'2026-11-20','KAYAKING',2,self.user_id,path=self.path)
        db.set_customer_manual_segments(self.customer_id,['ROWING'],self.user_id,self.path)
        result=db.set_customer_manual_segments(self.customer_id,[],self.user_id,self.path)
        self.assertEqual(result['manual_segments'],[])
        self.assertEqual(result['effective_segments'],['KAYAK'])
    def test_invalid_segment_is_rejected_without_changes(self):
        db.set_customer_manual_segments(self.customer_id,['KAYAK'],self.user_id,self.path)
        with self.assertRaises(ValueError): db.set_customer_manual_segments(self.customer_id,['SAILING'],self.user_id,self.path)
        with db.get_connection(self.path) as c:
            rows=[r[0] for r in c.execute("SELECT segment_code FROM customer_segments WHERE customer_id=? ORDER BY segment_code",(self.customer_id,))]
        self.assertEqual(rows,['KAYAK'])
    def test_profile_and_manual_segments_update_together(self):
        result=db.update_customer_profile(self.customer_id,{'customer_name':'اسم محدث','phone':'0111','manual_segments':['KAYAK']},self.user_id,self.path)
        self.assertEqual(result['manual_segments'],['KAYAK'])
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT customer_name,phone FROM customers WHERE customer_id=?',(self.customer_id,)).fetchone()
        self.assertEqual(tuple(row),('اسم محدث','0111'))

    def test_missing_customer_is_rejected(self):
        with self.assertRaises(ValueError): db.set_customer_manual_segments(999999,['KAYAK'],self.user_id,self.path)
    def test_change_is_audited(self):
        db.set_customer_manual_segments(self.customer_id,['KAYAK'],self.user_id,self.path)
        with db.get_connection(self.path) as c:
            row=c.execute("SELECT action,object_type,object_id FROM audit_log ORDER BY audit_id DESC LIMIT 1").fetchone()
        self.assertEqual(tuple(row),('UPDATE_SEGMENTS','customers',self.customer_id))

class Stage106CustomerSegmentUIWiringTests(unittest.TestCase):
    def test_customer_edit_form_exposes_manual_segments_and_preserves_system_tags(self):
        source=(Path(__file__).resolve().parents[1]/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('("segment","التصنيف اليدوي","combo",list(segment_labels),current_segment)',source)
        self.assertIn('db.update_customer_profile(customer_id,{',source)
        self.assertIn('\"manual_segments\":segment_labels[v[\"segment\"]]',source)
        dbsource=(Path(__file__).resolve().parents[1]/'src'/'database.py').read_text(encoding='utf-8')
        self.assertIn("source='MANUAL'",dbsource)
        self.assertIn('UPDATE_SEGMENTS',dbsource)

if __name__=='__main__': unittest.main()
