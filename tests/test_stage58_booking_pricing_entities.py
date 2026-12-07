import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as security

class Stage58BookingPricingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"stage58.sqlite"
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,"stage58_admin","مدير الاختبار","Stage58Pass#2026Strong")
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage58_admin'").fetchone()[0]
    def tearDown(self): self.tmp.cleanup()
    def test_percentage_discount_and_net_balance(self):
        rid=db.add_reservation({"reservation_date":"2026-11-21","participants":10,"unit_price":100,
            "discount_type":"PERCENT","discount_value":15,"booking_type":"GROUP","group_name":"مجموعة الجامعة",
            "entity_type":"جامعة","entity_name":"جامعة القاهرة","event_location":"نادي التجديف","governorate":"القاهرة"},
            self.user,self.path)
        with db.get_connection(self.path) as c:
            r=c.execute("SELECT * FROM reservations WHERE reservation_id=?",(rid,)).fetchone()
        self.assertEqual(r["total_amount"],1000)
        self.assertEqual(r["discount_amount"],150)
        self.assertEqual(r["net_amount"],850)
        self.assertEqual(r["paid_amount"],0)
        self.assertEqual(r["remaining_amount"],850)
        self.assertEqual(r["entity_name"],"جامعة القاهرة")
        self.assertEqual(r["governorate"],"القاهرة")
    def test_fixed_discount(self):
        rid=db.add_reservation({"reservation_date":"2026-11-21","participants":5,"total_amount":1500,
            "discount_type":"AMOUNT","discount_value":200},self.user,self.path)
        with db.get_connection(self.path) as c:
            r=c.execute("SELECT total_amount,discount_amount,net_amount FROM reservations WHERE reservation_id=?",(rid,)).fetchone()
        self.assertEqual(tuple(r),(1500,200,1300))
    def test_percentage_over_100_rejected(self):
        with self.assertRaises(ValueError):
            db.add_reservation({"reservation_date":"2026-11-21","participants":5,"total_amount":1500,
                "discount_type":"PERCENT","discount_value":101},self.user,self.path)
    def test_negative_amount_rejected(self):
        with self.assertRaises(ValueError):
            db.add_reservation({"reservation_date":"2026-11-21","participants":5,"total_amount":-10},self.user,self.path)
    def test_unit_price_calculates_gross(self):
        rid=db.add_reservation({"reservation_date":"2026-11-21","participants":4,"unit_price":75},self.user,self.path)
        with db.get_connection(self.path) as c:
            r=c.execute("SELECT total_amount,net_amount FROM reservations WHERE reservation_id=?",(rid,)).fetchone()
        self.assertEqual(tuple(r),(300,300))

if __name__=="__main__": unittest.main()
