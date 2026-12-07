import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage102EditValidationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "stage102.sqlite"
        db.initialize(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def _boat(self):
        with db.get_connection(self.path) as c:
            return c.execute("INSERT INTO boats(boat_name,boat_type,participant_capacity,status) VALUES('قارب اختبار','KAYAK',2,'AVAILABLE')").lastrowid

    def test_capacity_must_be_integer(self):
        boat_id = self._boat()
        with self.assertRaisesRegex(ValueError, "رقمًا صحيحًا"):
            db.edit_record("boats", boat_id, {"participant_capacity": "اثنان"}, 1, "تصحيح السعة", self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT participant_capacity FROM boats WHERE boat_id=?", (boat_id,)).fetchone()[0], 2)

    def test_capacity_must_be_positive(self):
        boat_id = self._boat()
        with self.assertRaisesRegex(ValueError, "لا يقل عن 1"):
            db.edit_record("boats", boat_id, {"participant_capacity": 0}, 1, "تصحيح السعة", self.path)

    def test_valid_numeric_values_are_normalized(self):
        boat_id = self._boat()
        db.edit_record("boats", boat_id, {"participant_capacity": "3"}, 1, "تحديث السعة", self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT participant_capacity FROM boats WHERE boat_id=?", (boat_id,)).fetchone()[0], 3)

    def test_negative_external_rental_cost_is_rejected(self):
        with db.get_connection(self.path) as c:
            customer_id = c.execute("INSERT INTO customers(customer_name) VALUES('عميل اختبار')").lastrowid
            reservation_id = c.execute("INSERT INTO reservations(reservation_date,customer_id,participants,total_amount,status) VALUES('2026-11-20',?,1,0,'CONFIRMED')", (customer_id,)).lastrowid
            permit_id = c.execute("INSERT INTO operation_permits(reservation_id,operation_date,participants,kayak_count,external_boats_count,external_boat_cost,status) VALUES(?,'2026-11-20',1,1,0,0,'OPEN')", (reservation_id,)).lastrowid
        with self.assertRaisesRegex(ValueError, "لا تقبل قيمة سالبة"):
            db.edit_record("operation_permits", permit_id, {"external_boat_cost": -10}, 1, "تصحيح التكلفة", self.path)

    def test_admin_edit_does_not_require_user_entered_reason(self):
        boat_id = self._boat()
        result = db.edit_record("boats", boat_id, {"notes": "ملاحظة"}, 1, "", self.path)
        self.assertEqual(result["after"]["notes"], "ملاحظة")

if __name__ == "__main__":
    unittest.main()
