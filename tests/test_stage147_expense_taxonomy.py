import os, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage147ExpenseTaxonomyTests(unittest.TestCase):
    def setUp(self):
        fd,self.path=tempfile.mkstemp(suffix='.sqlite'); os.close(fd)
        db.initialize(self.path)
    def tearDown(self):
        if os.path.exists(self.path): os.remove(self.path)
    def test_approved_thirteen_main_categories(self):
        rows=db.list_expense_taxonomy(path=self.path)
        mains={r['main_category_id']:r['main_category_name'] for r in rows}
        self.assertEqual(mains[1],'الأجور والمرتبات')
        self.assertEqual(mains[2],'مستلزمات تشغيل المعدات')
        self.assertEqual(mains[3],'الصيانة وقطع الغيار')
        self.assertEqual(mains[4],'المستلزمات والأدوات المساعدة')
        self.assertEqual(mains[7],'البيئة ونظافة مياه النهر')
        self.assertEqual(mains[13],'مصروفات أخرى')
        self.assertEqual(len(mains),13)
    def test_user_requested_subcategories_exist(self):
        rows=db.list_expense_taxonomy(path=self.path)
        pairs={(r['main_category_id'],r['sub_category_name']) for r in rows if r['sub_category_id'] is not None}
        expected=[(1,'أجر متابعة وإدارة موقع الأكاديمية الإلكتروني'),(1,'بدل انتقالات الكباتن'),
          (2,'بنزين اللنش'),(2,'الزيوت والشحوم'),(2,'الفلاتر'),
          (3,'قطع غيار الكاياك'),(3,'قطع غيار قوارب التجديف'),(3,'قطع غيار وإصلاحات المقر'),
          (4,'السترات الواقية (Life Jackets)'),(4,'الأقفال'),(4,'مستلزمات دواليب الحفظ'),
          (6,'الكهرباء والمياه'),(6,'التشجير والتجميل'),(7,'نظافة مياه النهر'),
          (8,'الأدوات الكهربائية'),(8,'أدوات ومستلزمات السباكة'),(11,'إكراميات العاملين'),
          (12,'سلف العاملين')]
        for item in expected: self.assertIn(item,pairs,item)
    def test_seed_is_idempotent_and_keeps_subcategory_ids(self):
        with db.get_connection(self.path) as c:
            before={r[0]:r[1] for r in c.execute('select sub_category_id,sub_category_name from expense_subcategories')}
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            after={r[0]:r[1] for r in c.execute('select sub_category_id,sub_category_name from expense_subcategories')}
        self.assertEqual(after,before)

    def test_subscription_expense_and_captain_payment_workspaces_expose_edit_delete_actions(self):
        app=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('("تصحيح بيانات الاشتراك المحدد",self.correct_selected_subscription_sale)',app)
        self.assertIn('def correct_selected_subscription_sale(self):',app)
        self.assertIn('db.correct_subscription_sale(sale_id,changes',app)
        self.assertIn('("تعديل ملاحظات المحدد",lambda:self.edit_selected_record_fields("captain_payments"))',app)
        self.assertIn('("إلغاء صرف الأجر المحدد بقيد عكسي",self.cancel_selected_captain_payment)',app)


    def test_legacy_subcategory_reparenting_preserves_id_and_expense_reference(self):
        with db.get_connection(self.path) as c:
            row=c.execute("select sub_category_id from expense_subcategories where sub_category_name='قطع غيار الكاياك'").fetchone()
            sid=int(row[0])
            c.execute("update expense_subcategories set main_category_id=2 where sub_category_id=?",(sid,))
            c.execute("update expenses set main_category_id=2 where sub_category_id=?",(sid,))
            c.execute("delete from schema_migrations where migration_key='stage147_expense_taxonomy'")
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            row=c.execute("select main_category_id from expense_subcategories where sub_category_id=?",(sid,)).fetchone()
            self.assertEqual(row[0],3)
            exp=c.execute("select main_category_id from expenses where sub_category_id=?",(sid,)).fetchall()
            self.assertTrue(all(r[0]==3 for r in exp))

    def test_all_expense_subcategories_have_valid_expense_accounts(self):
        with db.get_connection(self.path) as c:
            bad=c.execute("""select s.sub_category_name from expense_subcategories s left join accounts a on a.account_code=s.account_code
              where s.classification='EXPENSE' and (s.account_code is null or a.account_code is null or a.account_type<>'EXPENSE')""").fetchall()
        self.assertEqual(bad,[])

if __name__=='__main__': unittest.main()
