import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as security

class Stage59BookingFinanceControlsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "stage59.sqlite"
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c, "stage59_admin", "مدير الاختبار", "Stage59Pass#2026Strong")
            self.user = c.execute("SELECT user_id FROM users WHERE username='stage59_admin'").fetchone()[0]
            c.execute("INSERT INTO customers(customer_name,phone) VALUES('عميل تجريبي','01000000000')")
            self.customer = c.execute("SELECT customer_id FROM customers WHERE customer_name='عميل تجريبي'").fetchone()[0]
            self.activity = c.execute("SELECT activity_id FROM activities WHERE activity_name='KAYAKING'").fetchone()[0]
    def tearDown(self):
        self.tmp.cleanup()

    def make_booking(self, discount_type="NONE", discount_value=0):
        return db.add_reservation({
            "reservation_date":"2026-11-15", "participants":2, "total_amount":1000,
            "customer_id":self.customer, "activity_id":self.activity,
            "discount_type":discount_type, "discount_value":discount_value,
            "booking_type":"INDIVIDUAL", "status":"CONFIRMED"
        }, self.user, self.path)

    def test_discount_approval_is_audited_and_not_repeatable(self):
        rid = self.make_booking("PERCENT", 10)
        approved = db.approve_reservation_discount(rid, self.user, "موافقة المدير", self.path)
        self.assertEqual(approved["discount_status"], "APPROVED")
        self.assertEqual(approved["discount_amount"], 100)
        self.assertEqual(approved["net_amount"], 900)
        with self.assertRaisesRegex(ValueError, "من قبل"):
            db.approve_reservation_discount(rid, self.user, path=self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM audit_log WHERE action='APPROVE_DISCOUNT'").fetchone()[0], 1)

    def test_deposit_posts_cash_against_customer_advance_liability(self):
        rid = self.make_booking()
        did = db.record_reservation_deposit({
            "reservation_id":rid, "deposit_date":"2026-11-15",
            "amount":250, "payment_method":"Cash"
        }, self.user, self.path)
        with db.get_connection(self.path) as c:
            deposit = c.execute("SELECT * FROM reservation_deposits WHERE deposit_id=?", (did,)).fetchone()
            booking = c.execute("SELECT paid_amount,remaining_amount FROM reservations WHERE reservation_id=?", (rid,)).fetchone()
            lines = c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=?", (deposit["journal_id"],)).fetchall()
        self.assertEqual((deposit["amount"], deposit["applied_amount"]), (250, 0))
        self.assertEqual(tuple(booking), (250, 750))
        self.assertEqual([(x["account_code"],x["debit"],x["credit"]) for x in lines], [("101",250,0),("210",0,250)])

    def test_deposit_cannot_exceed_balance_or_use_unapproved_discount(self):
        rid = self.make_booking("AMOUNT", 100)
        with self.assertRaisesRegex(ValueError, "اعتماد الخصم"):
            db.record_reservation_deposit({"reservation_id":rid,"deposit_date":"2026-11-15","amount":10},self.user,self.path)
        db.approve_reservation_discount(rid,self.user,path=self.path)
        with self.assertRaisesRegex(ValueError, "تتجاوز المتبقي"):
            db.record_reservation_deposit({"reservation_id":rid,"deposit_date":"2026-11-15","amount":901},self.user,self.path)

    def test_reception_links_existing_booking_and_blocks_duplicate_revenue(self):
        rid = self.make_booking()
        result = db.add_reception_revenue({
            "reservation_id":rid, "operation_date":"2026-11-15", "customer_id":self.customer,
            "activity_id":self.activity, "participants":2, "total_amount":1000,
            "cash_amount":1000, "bank_amount":0, "vodafone_amount":0, "waffarha_amount":0
        }, self.user, self.path)
        self.assertEqual(result["reservation_id"], rid)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM reservations").fetchone()[0], 1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM revenues WHERE reservation_id=?", (rid,)).fetchone()[0], 1)
        with self.assertRaisesRegex(ValueError, "مرة أخرى"):
            db.add_reception_revenue({
                "reservation_id":rid, "operation_date":"2026-11-15", "customer_id":self.customer,
                "activity_id":self.activity, "participants":2, "total_amount":1000,
                "cash_amount":1000
            }, self.user, self.path)

    def test_deposit_is_applied_to_revenue_when_booking_is_executed(self):
        rid = self.make_booking()
        db.record_reservation_deposit({
            "reservation_id":rid, "deposit_date":"2026-11-15",
            "amount":250, "payment_method":"Cash"
        }, self.user, self.path)
        result = db.add_reception_revenue({
            "reservation_id":rid, "operation_date":"2026-11-15", "customer_id":self.customer,
            "activity_id":self.activity, "participants":2, "total_amount":750,
            "cash_amount":750
        }, self.user, self.path)
        self.assertEqual(result["reservation_id"], rid)
        with db.get_connection(self.path) as c:
            deposit = c.execute("SELECT amount,applied_amount FROM reservation_deposits WHERE reservation_id=?", (rid,)).fetchone()
            booking = c.execute("SELECT paid_amount,remaining_amount,status FROM reservations WHERE reservation_id=?", (rid,)).fetchone()
            application = c.execute("""SELECT l.account_code,l.debit,l.credit FROM journal_lines l
                JOIN journal_entries j USING(journal_id)
                WHERE j.transaction_type='RESERVATION_DEPOSIT_APPLY'""").fetchall()
        self.assertEqual(tuple(deposit), (250,250))
        self.assertEqual(tuple(booking), (1000,0,"ARRIVED"))
        self.assertEqual([(x["account_code"],x["debit"],x["credit"]) for x in application],
                         [("210",250,0),("402",0,250)])

    def test_day_close_becomes_ready_after_captain_rates_are_recorded(self):
        rid = self.make_booking()
        result = db.add_reception_revenue({
            "reservation_id":rid, "operation_date":"2026-11-15", "customer_id":self.customer,
            "activity_id":self.activity, "participants":2, "total_amount":1000,
            "cash_amount":1000
        }, self.user, self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO captains(captain_name,is_active) VALUES('كابتن جاهزية',1)")
            captain = c.execute("SELECT captain_id FROM captains WHERE captain_name='كابتن جاهزية'").fetchone()[0]
        rates = db.record_kayak_captain_rates(result["revenue_id"], "Yacht Drive", 2, [captain], self.user, self.path)
        self.assertTrue(rates[0]["paid_immediately"])
        self.assertTrue(db.get_day_close_readiness("2026-11-15", self.path)["ready"])
        with self.assertRaisesRegex(ValueError,"يُصرف تلقائيًا"):
            db.add_captain_payment({"payment_date":"2026-11-15","captain_id":captain,"wage_type":"KAYAK_DAILY",
                "amount":rates[0]["rate"],"payment_account_code":"101"}, self.user, self.path)
        self.assertTrue(db.assert_day_close_ready("2026-11-15", self.path))

    def test_reception_rejects_wrong_customer_for_booking(self):
        rid = self.make_booking()
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO customers(customer_name) VALUES('عميل آخر')")
            other = c.execute("SELECT customer_id FROM customers WHERE customer_name='عميل آخر'").fetchone()[0]
        with self.assertRaisesRegex(ValueError, "لا يطابق"):
            db.add_reception_revenue({
                "reservation_id":rid, "operation_date":"2026-11-15", "customer_id":other,
                "activity_id":self.activity, "participants":2, "total_amount":1000,
                "cash_amount":1000
            }, self.user, self.path)

    def test_day_close_reports_missing_kayak_captain_rates(self):
        rid = self.make_booking()
        db.add_reception_revenue({
            "reservation_id":rid, "operation_date":"2026-11-15", "customer_id":self.customer,
            "activity_id":self.activity, "participants":2, "total_amount":1000,
            "cash_amount":1000
        }, self.user, self.path)
        result = db.get_day_close_readiness("2026-11-15", self.path)
        self.assertFalse(result["ready"])
        self.assertEqual(result["missing_kayak_rates"][0]["revenue_id"], 1)
        with self.assertRaisesRegex(ValueError, "لا يمكن إغلاق اليوم"):
            db.assert_day_close_ready("2026-11-15", self.path)

if __name__ == "__main__":
    unittest.main()
