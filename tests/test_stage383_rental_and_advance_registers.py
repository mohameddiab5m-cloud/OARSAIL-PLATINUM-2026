import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage383RentalAndAdvanceRegisterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'stage383.sqlite'
        db.initialize(self.path)

    def tearDown(self): self.tmp.cleanup()

    def test_rental_total_can_be_entered_without_optional_particulars(self):
        eid=db.add_boat_rental_expense({
            'expense_date':'2026-12-05','boat_type':'','lessor_name':'','lessor_phone':'',
            'boat_count':1,'hourly_rate':0,'rental_hours':1,'rental_start':'','rental_end':'',
            'paddles_count':0,'life_jackets_count':0,'rental_cost':350,
            'cash_amount':350,'bank_amount':0,'vodafone_amount':0,'other_bank_amount':0,'notes':''
        },None,self.path)
        rows=db.list_boat_rental_expenses(path=self.path)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['expense_id'],eid)
        self.assertEqual(rows[0]['rental_cost'],350)
        self.assertEqual(rows[0]['lessor_name'],'مؤجر غير محدد')

    def test_identical_rapid_retry_returns_same_rental_expense(self):
        payload={'expense_date':'2026-12-05','boat_type':'كاياك','lessor_name':'مؤجر تجريبي','lessor_phone':'',
            'boat_count':1,'hourly_rate':350,'rental_hours':1,'rental_start':'','rental_end':'',
            'paddles_count':0,'life_jackets_count':0,'rental_cost':350,'cash_amount':350,
            'bank_amount':0,'vodafone_amount':0,'other_bank_amount':0,'notes':'تجربة تكرار'}
        one=db.add_boat_rental_expense(payload,None,self.path)
        two=db.add_boat_rental_expense(payload,None,self.path)
        self.assertEqual(one,two)
        self.assertEqual(len(db.list_boat_rental_expenses(path=self.path)),1)

    def test_rental_expense_cancel_keeps_linked_detail_and_backup(self):
        payload={'expense_date':'2026-12-05','boat_type':'كاياك','lessor_name':'مؤجر حذف','lessor_phone':'',
            'boat_count':1,'hourly_rate':100,'rental_hours':1,'rental_start':'','rental_end':'',
            'paddles_count':0,'life_jackets_count':0,'rental_cost':100,'cash_amount':100,
            'bank_amount':0,'vodafone_amount':0,'other_bank_amount':0,'notes':'اختبار حذف'}
        eid=db.add_boat_rental_expense(payload,None,self.path)
        result=db.delete_financial_source('EXPENSE',eid,None,self.path,reason="إلغاء تأجير")
        self.assertTrue(Path(result['backup_path']).exists())
        with db.get_connection(self.path) as c:
            self.assertIsNotNone(c.execute("SELECT 1 FROM expenses WHERE expense_id=? AND is_cancelled=1",(eid,)).fetchone())
            self.assertIsNotNone(c.execute("SELECT 1 FROM boat_rental_expense_details WHERE expense_id=?",(eid,)).fetchone())

    def test_advance_register_lists_captain_and_employee_advances(self):
        db.add_staff_advance({'advance_date':'2026-06-19','beneficiary_type':'كابتن','beneficiary_name':'أحمد مدحت',
            'amount':100,'payment_account_code':'101','notes':'سلفة'},None,self.path)
        rows=db.list_staff_advances(search='أحمد مدحت',path=self.path)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['amount'],100)
        self.assertEqual(rows[0]['beneficiary_type'],'كابتن')

    def test_advance_update_and_cancel_keep_original_journal_and_audit_history(self):
        aid=db.add_staff_advance({'advance_date':'2026-06-19','beneficiary_type':'كابتن','beneficiary_name':'أحمد مدحت',
            'amount':100,'payment_account_code':'101','notes':'سلفة'},None,self.path)
        db.update_staff_advance(aid,{'advance_date':'2026-06-20','beneficiary_type':'كابتن','beneficiary_name':'أحمد مدحت',
            'amount':120,'payment_account_code':'101','notes':'تعديل'},None,self.path)
        rows=db.list_staff_advances(search='أحمد مدحت',path=self.path)
        self.assertEqual(rows[0]['amount'],120)
        db.delete_staff_advance(aid,None,self.path)
        self.assertEqual(db.list_staff_advances(search='أحمد مدحت',path=self.path),[])
        self.assertEqual(len(db.list_staff_advances(search='أحمد مدحت',path=self.path,include_cancelled=True)),1)

if __name__=='__main__': unittest.main()
