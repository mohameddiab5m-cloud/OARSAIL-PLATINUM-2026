import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import database as db
import security_adapter as security


class Stage283MonthlyKayakOwnerSettlementTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "stage283_monthly.sqlite"
        db.initialize(self.path)
        with db.get_connection(self.path) as conn:
            security.create_first_admin(conn, "stage283_admin", "مدير الاختبار", "Stage283Pass#2026Strong")
            self.user_id = conn.execute(
                "SELECT user_id FROM users WHERE username='stage283_admin'"
            ).fetchone()[0]
            self.activity_id = conn.execute(
                "SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING' LIMIT 1"
            ).fetchone()[0]
            self.bords = conn.execute(
                "SELECT owner_id FROM kayak_owners WHERE owner_type='EXTERNAL' AND owner_name LIKE '%بوردز%' LIMIT 1"
            ).fetchone()[0]
            self.boats = conn.execute(
                "SELECT kayak_boat_id,owner_id FROM kayak_fleet_boats ORDER BY boat_code"
            ).fetchall()
            self.assertEqual(len(self.boats), 30)
            self.assertEqual(sum(1 for b in self.boats if int(b['owner_id']) == int(self.bords)), 17)
            # A large October amount is deliberately included to prove that monthly
            # settlements do not accumulate activity from the previous month.
            conn.execute(
                "INSERT INTO revenues(revenue_date,activity_id,description,total_amount,cash_amount,revenue_account_code) VALUES(?,?,?,?,?,?)",
                ("2026-10-15", self.activity_id, "إيراد شهر سابق لا يدخل في نوفمبر", 500000, 500000, "402"),
            )
            conn.execute(
                "INSERT INTO revenues(revenue_date,activity_id,description,total_amount,cash_amount,bank_amount,revenue_account_code) VALUES(?,?,?,?,?,?,?)",
                ("2026-11-10", self.activity_id, "إيراد كاياك نوفمبر بجميع وسائل التحصيل", 100000, 60000, 40000, "402"),
            )
            conn.execute(
                "INSERT INTO expenses(expense_date,description,amount,cash_amount,expense_account_code) VALUES(?,?,?,?,?)",
                ("2026-10-20", "ريت كباتن أكتوبر السابق", 50000, 50000, "5101"),
            )
            conn.execute(
                "INSERT INTO expenses(expense_date,description,amount,cash_amount,expense_account_code) VALUES(?,?,?,?,?)",
                ("2026-11-20", "ريت كباتن نوفمبر", 20000, 20000, "5101"),
            )
            # All 30 boats operate for 20 days in November: 600 boat-days.
            # Bords' 17 boats account for 340 of those boat-days.
            for boat in self.boats:
                for day in range(1, 21):
                    conn.execute(
                        "INSERT INTO kayak_boat_operations(kayak_boat_id,operation_date) VALUES(?,?)",
                        (int(boat['kayak_boat_id']), f"2026-11-{day:02d}"),
                    )
                # Prior-month operating days must not affect November's denominator.
                conn.execute(
                    "INSERT INTO kayak_boat_operations(kayak_boat_id,operation_date) VALUES(?,?)",
                    (int(boat['kayak_boat_id']), "2026-10-15"),
                )

    def tearDown(self):
        self.tmp.cleanup()

    def test_november_settlement_uses_only_november_revenue_wages_and_actual_boat_days(self):
        draft = db.create_kayak_owner_settlement(
            self.bords, "2026-11-01", "2026-11-30", 17, self.user_id, self.path
        )
        self.assertEqual(draft["total_kayak_revenue"], 100000)
        self.assertEqual(draft["captain_wages_amount"], 20000)
        self.assertEqual(draft["net_revenue"], 80000)
        self.assertEqual(draft["total_operating_boat_days"], 30)
        self.assertEqual(draft["owner_operating_boat_days"], 17)
        self.assertEqual(draft["total_boat_count_snapshot"], 30)
        self.assertEqual(draft["owner_boat_count_snapshot"], 17)
        self.assertEqual(draft["operating_days_snapshot"], 1)
        self.assertAlmostEqual(draft["boat_day_rate"], 80000 / 30, places=6)
        self.assertEqual(draft["due_amount"], 7706.67)
        self.assertEqual(draft["share_percent"], 17)
        self.assertEqual(len(draft["details"]), 17)

    def test_month_summary_auto_counts_distinct_kayak_revenue_days(self):
        with db.get_connection(self.path) as conn:
            conn.execute(
                "INSERT INTO revenues(revenue_date,activity_id,description,total_amount,cash_amount,revenue_account_code) VALUES(?,?,?,?,?,?)",
                ("2026-11-10", self.activity_id, "عملية ثانية في نفس اليوم", 2500, 2500, "402"),
            )
            conn.execute(
                "INSERT INTO revenues(revenue_date,activity_id,description,total_amount,cash_amount,revenue_account_code) VALUES(?,?,?,?,?,?)",
                ("2026-11-15", self.activity_id, "نشاط يوم آخر", 3500, 3500, "402"),
            )
        summary = db.kayak_owner_month_summary("2026-11-01", "2026-11-30", self.path)
        self.assertEqual(summary["total_kayak_revenue"], 106000)
        self.assertEqual(summary["captain_wages_amount"], 20000)
        self.assertEqual(summary["net_revenue"], 86000)
        self.assertEqual(summary["kayak_operating_days"], 2)

    def test_monthly_rate_is_adjustable_and_historical_snapshot_is_preserved(self):
        draft = db.create_kayak_owner_settlement(
            self.bords, "2026-11-01", "2026-11-30", 15, self.user_id, self.path
        )
        self.assertEqual(draft["due_amount"], 6800)
        self.assertEqual(draft["share_percent"], 15)
        with db.get_connection(self.path) as conn:
            conn.execute(
                "UPDATE kayak_owners SET default_share_percent=20 WHERE owner_id=?", (self.bords,)
            )
        saved = db.kayak_owner_settlement_report(draft["settlement_id"], self.path)
        self.assertEqual(saved["share_percent"], 15)
        self.assertEqual(saved["due_amount"], 6800)

    def test_approved_settlement_and_payment_post_balanced_journals_once(self):
        draft = db.create_kayak_owner_settlement(
            self.bords, "2026-11-01", "2026-11-30", 17, self.user_id, self.path
        )
        approved = db.approve_kayak_owner_settlement(draft["settlement_id"], self.user_id, self.path)
        paid = db.pay_kayak_owner_settlement(
            {
                "settlement_id": draft["settlement_id"],
                "payment_date": "2026-11-30",
                "amount": 7706.67,
                "payment_account_code": "101",
                "notes": "سداد اختبار كامل",
            },
            self.user_id,
            self.path,
        )
        self.assertEqual(paid["remaining_amount"], 0)
        with db.get_connection(self.path) as conn:
            rows = conn.execute(
                """SELECT j.journal_id, SUM(l.debit) debit, SUM(l.credit) credit
                   FROM journal_entries j JOIN journal_lines l USING(journal_id)
                   WHERE j.journal_id IN (?,?) GROUP BY j.journal_id ORDER BY j.journal_id""",
                (approved["journal_id"], paid["journal_id"]),
            ).fetchall()
            self.assertEqual(len(rows), 2)
            for row in rows:
                self.assertAlmostEqual(float(row["debit"]), float(row["credit"]), places=2)
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM kayak_owner_payments WHERE settlement_id=?", (draft["settlement_id"],)).fetchone()[0],
                1,
            )


if __name__ == "__main__":
    unittest.main()

class Stage332OwnerBankAndEditTests(Stage283MonthlyKayakOwnerSettlementTests):
    def test_bank_details_are_saved_on_owner_and_snapshotted_in_settlement(self):
        owner = db.kayak_owners_list(path=self.path, include_inactive=True)
        bords = next(x for x in owner if int(x['owner_id']) == int(self.bords))
        db.update_kayak_owner(self.bords, {
            'owner_name': bords['owner_name'], 'share_percent': 17,
            'bank_name': 'البنك الأهلي المصري', 'bank_account_number': '123456789',
            'bank_account_holder': 'Boards and Boats', 'is_active': True,
        }, self.user_id, self.path)
        draft = db.create_kayak_owner_settlement(
            self.bords, '2026-11-01', '2026-11-30', 17, self.user_id, self.path
        )
        self.assertEqual(draft['bank_name_snapshot'], 'البنك الأهلي المصري')
        self.assertEqual(draft['bank_account_number_snapshot'], '123456789')
        self.assertEqual(draft['bank_account_holder_snapshot'], 'Boards and Boats')
        db.update_kayak_owner(self.bords, {
            'owner_name': bords['owner_name'], 'share_percent': 17,
            'bank_name': 'بنك مصر', 'bank_account_number': '999',
            'bank_account_holder': 'حساب جديد', 'is_active': True,
        }, self.user_id, self.path)
        historical = db.kayak_owner_settlement_report(draft['settlement_id'], self.path)
        self.assertEqual(historical['bank_name_snapshot'], 'البنك الأهلي المصري')
        self.assertEqual(historical['bank_account_number_snapshot'], '123456789')

    def test_reversed_unpaid_settlement_can_be_recalculated_and_reposted_without_duplicate_current_journal(self):
        draft = db.create_kayak_owner_settlement(
            self.bords, '2026-11-01', '2026-11-30', 17, self.user_id, self.path
        )
        first = db.approve_kayak_owner_settlement(draft['settlement_id'], self.user_id, self.path)
        reversed_entry = db.reverse_kayak_owner_settlement(
            draft['settlement_id'], '2026-12-01', 'تصحيح نسبة الاتفاق', self.user_id, self.path
        )
        recalculated = db.create_kayak_owner_settlement(
            self.bords, '2026-11-01', '2026-11-30', 15, self.user_id, self.path
        )
        self.assertEqual(recalculated['status'], 'DRAFT')
        self.assertEqual(recalculated['share_percent'], 15)
        second = db.approve_kayak_owner_settlement(draft['settlement_id'], self.user_id, self.path)
        self.assertNotEqual(first['journal_id'], second['journal_id'])
        current = db.kayak_owner_settlement_report(draft['settlement_id'], self.path)
        self.assertEqual(current['status'], 'APPROVED')
        self.assertEqual(current['reversal_journal_id'], reversed_entry['reversal_journal_id'])
        with db.get_connection(self.path) as conn:
            posted = conn.execute(
                "SELECT COUNT(*) FROM journal_entries WHERE transaction_type='KAYAK_OWNER_ACCRUAL' AND reference_id=? AND is_posted=1",
                (draft['settlement_id'],),
            ).fetchone()[0]
            self.assertEqual(posted, 2)  # original plus corrected accrual; original has a matching reversal.

    def test_settlement_counts_boats_only_on_days_with_kayak_revenue(self):
        summary = db.kayak_owner_month_summary("2026-11-01", "2026-11-30", self.path)
        self.assertEqual(summary["kayak_operating_days"], 1)
        self.assertEqual(summary["fleet_boats_used_count"], 30)
        self.assertEqual(summary["total_operating_boat_days"], 30)
        draft = db.create_kayak_owner_settlement(
            self.bords, '2026-11-01', '2026-11-30', 17, self.user_id, self.path,
            total_boat_count=30, owner_boat_count=17, operating_days=1,
        )
        self.assertEqual(draft['due_amount'], 7706.67)
        with self.assertRaisesRegex(ValueError, 'أيام وجود إيراد كاياك هو 1'):
            db.create_kayak_owner_settlement(
                self.bords, '2026-11-01', '2026-11-30', 17, self.user_id, self.path,
                total_boat_count=30, owner_boat_count=17, operating_days=20,
            )
