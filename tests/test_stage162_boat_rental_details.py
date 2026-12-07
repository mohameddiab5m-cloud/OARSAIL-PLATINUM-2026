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

class Stage162BoatRentalDetailsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'rental.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as con:
            con.execute("INSERT OR IGNORE INTO activities(activity_name,revenue_account_code,is_active) VALUES('BOAT_RENTAL','403',1)")
            self.activity_id = con.execute("SELECT activity_id FROM activities WHERE activity_name='BOAT_RENTAL'").fetchone()[0]

    def tearDown(self):
        self.tmp.cleanup()

    def _revenue(self):
        return db.add_revenue({
            'revenue_date':'2026-11-22','activity_id':self.activity_id,
            'description':'تأجير مركب من الغير','customer_name':'عميل تجريبي',
            'total_amount':240,'cash_amount':240,'revenue_account_code':'403',
            'quantity':2,'unit_price':60,'calculation_type':'QUANTITY_PLUS_DIRECT'
        },None,self.path)

    def test_saves_complete_rental_particulars(self):
        rid=self._revenue()
        detail_id=db.add_boat_rental_revenue_details(rid,{
            'boat_type':'كاياك','boat_count':2,'hourly_rate':60,'rental_hours':2,
            'rental_start':'09:00','rental_end':'11:00','lessor_name':'مؤجر تجريبي',
            'lessor_phone':'01000000000','paddles_count':2,'life_jackets_count':2,
            'rental_cost':100,'notes':'تجربة'
        },None,self.path)
        with db.get_connection(self.path) as con:
            row=con.execute('SELECT * FROM boat_rental_revenue_details WHERE rental_detail_id=?',(detail_id,)).fetchone()
        self.assertEqual(row['revenue_id'],rid)
        self.assertEqual(row['boat_count'],2)
        self.assertEqual(row['lessor_phone'],'01000000000')
        self.assertEqual(row['rental_cost'],100)

    def test_lessor_contact_is_not_required_for_academy_boat_revenue(self):
        # This workflow records the academy's own boat rental to a customer.
        # Lessor identity belongs to the separate third-party rental-expense workflow.
        rid=self._revenue()
        detail_id=db.add_boat_rental_revenue_details(rid,{
            'boat_type':'كاياك','boat_count':1,'hourly_rate':50,'rental_hours':1,
            'rental_start':'09:00','rental_end':'10:00','lessor_name':'','lessor_phone':''
        },None,self.path)
        with db.get_connection(self.path) as con:
            row=con.execute('SELECT lessor_name,lessor_phone FROM boat_rental_revenue_details WHERE rental_detail_id=?',(detail_id,)).fetchone()
        self.assertEqual(row['lessor_name'],'')
        self.assertEqual(row['lessor_phone'],'')

if __name__ == '__main__':
    unittest.main()
