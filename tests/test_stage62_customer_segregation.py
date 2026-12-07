import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as security

class Stage62CustomerSegregationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'stage62.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'seg_admin','مدير','Segregation#2026Pass')
            self.user=c.execute("SELECT user_id FROM users WHERE username='seg_admin'").fetchone()[0]
    def tearDown(self): self.tmp.cleanup()

    def add_customer(self,name,segment,phone):
        return db.add_customer({'customer_name':name,'phone':phone,'segment_code':segment},user_id=self.user,path=self.path)

    def test_kayak_and_rowing_lists_are_separate(self):
        kayak=self.add_customer('عميل كاياك','KAYAK','0101')
        rower=self.add_customer('متدرب تجديف','ROWING','0102')
        self.assertEqual([x['customer_id'] for x in db.customer_segment_list('KAYAK',self.path)],[kayak])
        self.assertEqual([x['customer_id'] for x in db.customer_segment_list('ROWING',self.path)],[rower])

    def test_same_person_can_be_in_both_segments_without_duplicate_customer_record(self):
        cid=self.add_customer('عميل مشترك','KAYAK','0103')
        db.assign_customer_segment(cid,'ROWING',self.user,self.path)
        self.assertEqual(len(db.customer_segment_list('KAYAK',self.path)),1)
        self.assertEqual(len(db.customer_segment_list('ROWING',self.path)),1)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM customers WHERE customer_id=?',(cid,)).fetchone()[0],1)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM customer_segments WHERE customer_id=?',(cid,)).fetchone()[0],2)

    def test_assign_is_idempotent_and_audited(self):
        cid=self.add_customer('عميل','KAYAK','0104')
        db.assign_customer_segment(cid,'KAYAK',self.user,self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM customer_segments WHERE customer_id=? AND segment_code='KAYAK'",(cid,)).fetchone()[0],1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM audit_log WHERE action='ASSIGN_SEGMENT' AND object_id=?",(cid,)).fetchone()[0],1)

    def test_invalid_segment_is_rejected(self):
        with self.assertRaisesRegex(ValueError,'نوع ملف العميل'):
            self.add_customer('غير صحيح','OTHER','0105')
        cid=self.add_customer('عميل','KAYAK','0106')
        with self.assertRaisesRegex(ValueError,'نوع ملف العميل'):
            db.assign_customer_segment(cid,'OTHER',self.user,self.path)

    def test_migration_backfills_rowing_membership_from_linked_attendance(self):
        cid=self.add_customer('متدرب قديم','ROWING','0107')
        # Remove the explicit segment to emulate a pre-stage-62 customer, then create a historic rowing link.
        with db.get_connection(self.path) as c:
            c.execute("DELETE FROM customer_segments WHERE customer_id=?",(cid,))
            # A subscription with an explicit customer link is reliable evidence of rowing membership.
            plan=c.execute('SELECT plan_id FROM subscription_plans ORDER BY plan_id LIMIT 1').fetchone()[0]
            c.execute("INSERT INTO subscription_sales(sale_date,plan_id,customer_name,amount,payment_method,payment_account_code,customer_id) VALUES('2026-11-15',?,?,100,'Cash','101',?)",(plan,'متدرب قديم',cid))
        # Re-running initialize applies the additive migration backfill.
        db.initialize(self.path)
        self.assertEqual([x['customer_id'] for x in db.customer_segment_list('ROWING',self.path)],[cid])

    def test_kayak_reception_automatically_classifies_customer(self):
        cid=self.add_customer('عميل استقبال','', '0109')
        with db.get_connection(self.path) as c:
            aid=c.execute("SELECT activity_id FROM activities WHERE activity_name='KAYAKING'").fetchone()[0]
        db.add_reception_revenue({'operation_date':'2026-11-15','customer_id':cid,'activity_id':aid,
            'participants':1,'total_amount':100,'cash_amount':100},self.user,self.path)
        self.assertEqual([x['customer_id'] for x in db.customer_segment_list('KAYAK',self.path)],[cid])
        self.assertEqual(db.customer_segment_list('ROWING',self.path),[])

    def test_rowing_subscription_rejects_unclassified_customer_without_auto_assignment(self):
        cid=self.add_customer('متدرب اشتراك','', '0110')
        with db.get_connection(self.path) as c:
            plan=c.execute('SELECT plan_id FROM subscription_plans ORDER BY plan_id LIMIT 1').fetchone()[0]
        with self.assertRaisesRegex(ValueError,'لا يمكن بيع اشتراك إلا لعميل مسجل ضمن عملاء التجديف'):
            db.add_subscription({'sale_date':'2026-11-15','plan_id':plan,'customer_name':'متدرب اشتراك',
                'customer_id':cid,'amount':100,'payment_method':'Cash'},self.user,self.path)
        self.assertEqual(db.customer_segment_list('ROWING',self.path),[])
        self.assertEqual(db.customer_segment_list('KAYAK',self.path),[])
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM subscription_sales WHERE customer_id=?',(cid,)).fetchone()[0],0)

    def test_ui_exposes_separate_customer_pages_and_rowing_picker_filter(self):
        app=(Path(__file__).resolve().parents[1]/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('سجل عملاء الكاياك',app)
        self.assertIn('سجل متدربي التجديف',app)
        self.assertIn("segment_code='ROWING'",app)
        self.assertIn('def reception_rowing_subscription(self,customer_id,customer_name):',app)

    def test_legacy_name_only_records_are_backfilled_only_when_name_is_unique(self):
        unique=self.add_customer('متدرب قديم فريد','', '0111')
        duplicate_a=self.add_customer('اسم مكرر','', '0112')
        duplicate_b=self.add_customer('اسم مكرر','', '0113')
        with db.get_connection(self.path) as c:
            plan=c.execute('SELECT plan_id FROM subscription_plans ORDER BY plan_id LIMIT 1').fetchone()[0]
            c.execute("INSERT INTO subscription_sales(sale_date,plan_id,customer_name,amount,payment_method,payment_account_code) VALUES('2026-11-15',?,'متدرب قديم فريد',100,'Cash','101')",(plan,))
            c.execute("INSERT INTO subscription_sales(sale_date,plan_id,customer_name,amount,payment_method,payment_account_code) VALUES('2026-11-15',?,'اسم مكرر',100,'Cash','101')",(plan,))
            kayak=c.execute("SELECT activity_id FROM activities WHERE activity_name='KAYAKING'").fetchone()[0]
            c.execute("INSERT INTO revenues(revenue_date,activity_id,description,customer_name,total_amount,cash_amount,revenue_account_code) VALUES('2026-11-15',?,'رحلة','اسم مكرر',100,100,'402')",(kayak,))
        db.initialize(self.path)
        rower_ids=[x['customer_id'] for x in db.customer_segment_list('ROWING',self.path)]
        kayak_ids=[x['customer_id'] for x in db.customer_segment_list('KAYAK',self.path)]
        self.assertIn(unique,rower_ids)
        self.assertNotIn(duplicate_a,kayak_ids); self.assertNotIn(duplicate_b,kayak_ids)
        self.assertNotIn(duplicate_a,rower_ids); self.assertNotIn(duplicate_b,rower_ids)

    def test_old_unclassified_customers_are_not_assigned_to_both_lists(self):
        with db.get_connection(self.path) as c:
            cur=c.execute("INSERT INTO customers(customer_name,phone) VALUES('قديم غير مصنف','0108')")
            cid=cur.lastrowid
        self.assertNotIn(cid,[x['customer_id'] for x in db.customer_segment_list('KAYAK',self.path)])
        self.assertNotIn(cid,[x['customer_id'] for x in db.customer_segment_list('ROWING',self.path)])

if __name__=='__main__': unittest.main()
