import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import database as db
import security_adapter as security


class Stage296RequestedModelsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "stage296.sqlite"
        db.initialize(self.path)
        with db.get_connection(self.path) as conn:
            security.create_first_admin(conn, "stage296_admin", "مدير الاختبار", "Stage296Pass#2026Strong")
            self.user_id = conn.execute("SELECT user_id FROM users WHERE username='stage296_admin'").fetchone()[0]

    def tearDown(self):
        self.tmp.cleanup()

    def test_transport_allowance_creates_expense_detail_and_balanced_journal(self):
        with db.get_connection(self.path) as conn:
            kayak_activity_id = conn.execute(
                "SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING' LIMIT 1"
            ).fetchone()[0]
        result = db.add_transport_allowance({
            "allowance_type": "بدل مواصلات",
            "beneficiary_name": "اسم تجريبي",
            "allowance_date": "2026-11-30",
            "reason": "انتقال لمهمة عمل",
            "origin": "الأكاديمية",
            "destination": "موقع المهمة",
            "amount": 130,
            "payment_account_code": "101",
            "activity_id": kayak_activity_id,
            "notes": "اختبار",
        }, self.user_id, self.path)
        rows = db.transport_allowances_list(path=self.path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["beneficiary_name"], "اسم تجريبي")
        self.assertEqual(rows[0]["expense_account_code"], "5107")
        self.assertEqual(rows[0]["activity_name"], "KAYAKING")
        self.assertEqual(rows[0]["journal_id"], result["journal_id"])
        with db.get_connection(self.path) as conn:
            lines = conn.execute(
                "SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=?",
                (result["journal_id"],),
            ).fetchall()
            self.assertEqual({r["account_code"] for r in lines}, {"5107", "101"})
            self.assertAlmostEqual(sum(r["debit"] for r in lines), 130)
            self.assertAlmostEqual(sum(r["credit"] for r in lines), 130)

    def test_manual_boat_days_formula_includes_direct_costs_and_keeps_month_scoped_data(self):
        with db.get_connection(self.path) as conn:
            activity_id = conn.execute(
                "SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING' LIMIT 1"
            ).fetchone()[0]
            owner_id = conn.execute(
                "SELECT owner_id FROM kayak_owners WHERE owner_type='EXTERNAL' AND owner_name LIKE '%بوردز%' LIMIT 1"
            ).fetchone()[0]
            conn.execute(
                "INSERT INTO revenues(revenue_date,activity_id,description,total_amount,cash_amount,revenue_account_code) VALUES(?,?,?,?,?,?)",
                ("2026-11-10", activity_id, "إيراد كاياك", 100000, 100000, "402"),
            )
            for boat in conn.execute("SELECT kayak_boat_id FROM kayak_fleet_boats").fetchall():
                conn.execute("INSERT INTO kayak_boat_operations(kayak_boat_id,operation_date) VALUES(?,?)",
                             (boat["kayak_boat_id"], "2026-11-10"))
            conn.execute(
                "INSERT INTO expenses(expense_date,activity_id,description,amount,cash_amount,expense_account_code) VALUES(?,?,?,?,?,?)",
                ("2026-11-11", activity_id, "تكاليف مباشرة", 5000, 5000, "5300"),
            )
            conn.execute(
                "INSERT INTO expenses(expense_date,description,amount,cash_amount,expense_account_code) VALUES(?,?,?,?,?)",
                ("2026-11-12", "أجور كباتن", 20000, 20000, "5101"),
            )
        draft = db.create_kayak_owner_settlement(
            owner_id, "2026-11-01", "2026-11-30", 17, self.user_id, self.path,
            total_boat_count=30, owner_boat_count=17, operating_days=1,
        )
        self.assertEqual(draft["total_kayak_revenue"], 100000)
        self.assertEqual(draft["captain_wages_amount"], 20000)
        self.assertEqual(draft["direct_operating_costs_amount"], 5000)
        self.assertEqual(draft["net_revenue"], 75000)
        self.assertEqual(draft["total_operating_boat_days"], 30)
        self.assertEqual(draft["owner_operating_boat_days"], 17)
        self.assertAlmostEqual(draft["boat_day_rate"], 2500)
        self.assertEqual(draft["due_amount"], 7225)
        self.assertEqual(draft["manual_formula_snapshot"], 0)

    def test_reinitialization_is_additive_and_preserves_existing_records(self):
        db.add_transport_allowance({
            "allowance_type": "رسوم طرق",
            "beneficiary_name": "اختبار الحفاظ على البيانات",
            "allowance_date": "2026-11-29",
            "reason": "اختبار ترحيل إضافي",
            "amount": 45,
            "payment_account_code": "101",
        }, self.user_id, self.path)
        with db.get_connection(self.path) as conn:
            before = (
                conn.execute("SELECT COUNT(*) FROM transport_allowance_details").fetchone()[0],
                conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0],
                conn.execute("SELECT COUNT(*) FROM journal_entries").fetchone()[0],
            )
        db.initialize(self.path)
        with db.get_connection(self.path) as conn:
            after = (
                conn.execute("SELECT COUNT(*) FROM transport_allowance_details").fetchone()[0],
                conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0],
                conn.execute("SELECT COUNT(*) FROM journal_entries").fetchone()[0],
            )
        self.assertEqual(after, before)

    def test_app_wires_direct_kayak_name_choices_and_home_transport_button(self):
        app_text = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        self.assertIn('kayak_name_defaults=["عملاء كاياك نقدي","عملاء كاياك وفرها"] if is_kayak else []', app_text)
        self.assertNotIn('kayak_name_defaults=["عملاء كاياك نقدي","عملاء كاياك وفرها","عملاء كاياك تريبس"]', app_text)
        self.assertIn('("الانتقالات وبدلات المواصلات","expenses","transport_allowance")', app_text)
        self.assertIn('"transport_allowance":self.show_transport_allowance_form', app_text)
        self.assertIn("def show_transport_allowance_form(self):", app_text)


if __name__ == "__main__":
    unittest.main()
