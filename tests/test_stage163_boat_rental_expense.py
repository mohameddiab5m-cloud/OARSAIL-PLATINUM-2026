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

class Stage163BoatRentalExpenseTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'rental_expense.sqlite'
        db.initialize(self.path)

    def tearDown(self): self.tmp.cleanup()

    def payload(self):
        return {'expense_date':'2026-11-22','lessor_name':'مؤجر اختبار','lessor_phone':'01012345678',
            'boat_type':'كاياك','boat_count':2,'hourly_rate':75,'rental_hours':3,
            'rental_start':'09:00','rental_end':'12:00','paddles_count':2,'life_jackets_count':4,
            'rental_cost':450,'cash_amount':300,'bank_amount':150,'vodafone_amount':0,
            'other_bank_amount':0,'notes':'اختبار تأجير من الغير'}

    def test_creates_expense_supplier_detail_and_balanced_journal(self):
        eid=db.add_boat_rental_expense(self.payload(),None,self.path)
        with db.get_connection(self.path) as c:
            expense=c.execute('SELECT * FROM expenses WHERE expense_id=?',(eid,)).fetchone()
            detail=c.execute('SELECT * FROM boat_rental_expense_details WHERE expense_id=?',(eid,)).fetchone()
            supplier=c.execute('SELECT * FROM suppliers WHERE supplier_id=?',(expense['supplier_id'],)).fetchone()
            lines=c.execute("SELECT jl.debit,jl.credit FROM journal_entries je JOIN journal_lines jl USING(journal_id) WHERE je.transaction_type='EXPENSE' AND je.reference_id=?",(eid,)).fetchall()
        self.assertEqual(expense['expense_account_code'],'5116')
        self.assertEqual(expense['amount'],450)
        self.assertEqual(supplier['supplier_name'],'مؤجر اختبار')
        self.assertEqual(supplier['phone'],'01012345678')
        self.assertEqual(detail['boat_count'],2)
        self.assertEqual(detail['life_jackets_count'],4)
        self.assertAlmostEqual(sum(x['debit'] for x in lines),450)
        self.assertAlmostEqual(sum(x['credit'] for x in lines),450)

    def test_allows_manual_total_and_optional_lessor_phone(self):
        p=self.payload(); p['rental_cost']=400; p['cash_amount']=250; p['bank_amount']=150
        eid=db.add_boat_rental_expense(p,None,self.path)
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT amount FROM expenses WHERE expense_id=?',(eid,)).fetchone()
        self.assertEqual(row['amount'],400)
        p=self.payload(); p['lessor_phone']=''
        eid2=db.add_boat_rental_expense(p,None,self.path)
        self.assertTrue(eid2)

if __name__=='__main__': unittest.main()
