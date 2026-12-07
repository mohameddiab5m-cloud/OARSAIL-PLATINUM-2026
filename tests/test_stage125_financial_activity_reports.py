import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


class Stage125ActivityFinancialReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "stage125.sqlite"
        db.initialize(self.path)
        from security_adapter import create_first_admin
        with db.get_connection(self.path) as c:
            create_first_admin(c, "stage125_admin", "مدير الاختبار", "Test#Pass125Strong")
            self.user_id = c.execute("SELECT user_id FROM users WHERE username='stage125_admin'").fetchone()[0]
            self.kayak_activity = c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()[0]
            self.rowing_activity = c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='ROWING'").fetchone()[0]
            self.customer = c.execute("INSERT INTO customers(customer_name) VALUES('عميل اختبار')").lastrowid
            c.execute("INSERT INTO customer_segments(customer_id,segment_code,source) VALUES(?,'ROWING','TEST')", (self.customer,))
            self.captain = c.execute("INSERT INTO captains(captain_name) VALUES('كابتن اختبار')").lastrowid
            self.boat = c.execute("INSERT INTO boats(boat_code,boat_name,participant_capacity) VALUES('T-01','مركب اختبار',4)").lastrowid

    def tearDown(self):
        self.tmp.cleanup()

    def test_kayak_report_separates_unallocated_cost_and_estimates_per_boat_operation(self):
        revenue_id = db.add_revenue({
            "revenue_date": "2026-06-12", "activity_id": self.kayak_activity,
            "description": "تشغيل كاياك", "customer_name": "عميل اختبار",
            "total_amount": 1200, "cash_amount": 1200,
        }, self.user_id, self.path)
        db.record_kayak_captain_rates(revenue_id, "Yacht Drive", 2, [self.captain], self.user_id, self.path, rate_value=100)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO expenses(expense_date,activity_id,description,amount,cash_amount,expense_account_code) VALUES('2026-06-12',?,'وقود كاياك',100,100,'6200')", (self.kayak_activity,))
            c.execute("INSERT INTO expenses(expense_date,activity_id,description,amount,cash_amount,expense_account_code) VALUES('2026-06-13',NULL,'مصروف مشترك',50,50,'6200')")
            rid = c.execute("INSERT INTO reservations(reservation_date,activity_id,participants,total_amount) VALUES('2026-06-12',?,2,1200)", (self.kayak_activity,)).lastrowid
            c.execute("UPDATE revenues SET reservation_id=? WHERE revenue_id=?", (rid, revenue_id))
            c.execute("INSERT INTO operation_permits(reservation_id,operation_date,participants,kayak_count,external_boats_count) VALUES(?,?,?,?,?)", (rid, '2026-06-12', 2, 2, 1))
        report = db.kayak_net_revenue_report("2026-06-01", "2026-06-30", 17, self.path)
        self.assertEqual(report["gross_revenue"], 1200)
        self.assertEqual(report["operating_expenses"], 100)
        self.assertEqual(report["unallocated_expenses"], 50)
        self.assertEqual(report["captain_wages_separate"], 100)
        self.assertEqual(report["captain_wages_paid"], 100)
        self.assertEqual(report["captain_wages_accrued"], 0)
        self.assertEqual(report["net_revenue"], 1000)
        self.assertEqual(report["boat_units_operated"], 3)
        self.assertAlmostEqual(report["average_revenue_per_boat_operation"], 400)

    def test_rowing_report_sums_subscription_and_activity_revenue_and_wages(self):
        user_id = self.user_id
        sale_id = db.add_subscription({
            "sale_date": "2026-06-12", "plan_id": 38, "customer_name": "عميل اختبار",
            "customer_id": self.customer, "amount": 200, "payment_method": "Cash",
        }, user_id, self.path)
        db.add_rowing_session({
            "session_date": "2026-06-12", "start_time": "16:00", "end_time": "17:00",
            "boat_id": self.boat, "captain_id": self.captain,
            "participants": [{"participant_name": "عميل اختبار", "customer_id": self.customer,
                               "subscription_sale_id": sale_id}],
        }, user_id, self.path)
        monthly_sale_id = db.add_subscription({
            "sale_date": "2026-06-12", "plan_id": 52, "customer_name": "عميل اختبار",
            "customer_id": self.customer, "amount": 700, "payment_method": "Cash",
        }, user_id, self.path)
        db.add_revenue({
            "revenue_date": "2026-06-13", "activity_id": self.rowing_activity,
            "description": "خدمة تجديف إضافية", "customer_name": "عميل اختبار",
            "total_amount": 150, "cash_amount": 150,
        }, user_id, self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO expenses(expense_date,activity_id,description,amount,cash_amount,expense_account_code) VALUES('2026-06-12',?,'صيانة تجديف',25,25,'6200')", (self.rowing_activity,))
            c.execute("INSERT INTO captain_payments(payment_date,captain_id,wage_type,amount,payment_account_code,notes) VALUES('2026-06-30',?,'ROWING_MONTHLY',180,'101','أجر شهري')", (self.captain,))
            one_account = c.execute("SELECT jl.account_code FROM journal_entries je JOIN journal_lines jl USING(journal_id) WHERE je.transaction_type='SUBSCRIPTION' AND je.reference_id=? AND jl.credit>0", (sale_id,)).fetchone()[0]
            monthly_account = c.execute("SELECT jl.account_code FROM journal_entries je JOIN journal_lines jl USING(journal_id) WHERE je.transaction_type='SUBSCRIPTION' AND je.reference_id=? AND jl.credit>0", (monthly_sale_id,)).fetchone()[0]
        self.assertEqual(one_account, '401')
        self.assertEqual(monthly_account, '404')
        report = db.rowing_net_revenue_report("2026-06-01", "2026-06-30", self.path)
        self.assertEqual(report["subscription_revenue"], 700)
        self.assertEqual(report["activity_revenue"], 350)
        self.assertEqual(report["gross_revenue"], 1050)
        self.assertEqual(report["captain_wages_monthly_paid"], 180)
        self.assertEqual(report["net_after_monthly_wages"], 870)
        self.assertEqual(report["operating_expenses"], 25)
        self.assertEqual(report["captain_wages_accrued"], 0)
        self.assertEqual(report["net_revenue"], 845)
        self.assertEqual(report["sessions_count"], 1)
        self.assertEqual(report["single_session_sales_count"], 1)
        self.assertEqual(report["subscriptions_count"], 1)

    def test_daily_kayak_report_groups_each_day_and_keeps_rates_operational_only(self):
        revenue_id = db.add_revenue({
            "revenue_date": "2026-06-12", "activity_id": self.kayak_activity,
            "description": "تشغيل كاياك", "customer_name": "عميل اختبار",
            "total_amount": 500, "cash_amount": 500,
        }, self.user_id, self.path)
        db.record_kayak_captain_rates(revenue_id, "Yacht Drive", 1, [self.captain], self.user_id, self.path, rate_value=80)
        db.add_revenue({
            "revenue_date": "2026-06-13", "activity_id": self.kayak_activity,
            "description": "تشغيل آخر", "customer_name": "عميل اختبار",
            "total_amount": 300, "cash_amount": 300,
        }, self.user_id, self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO expenses(expense_date,activity_id,description,amount,cash_amount,expense_account_code) VALUES('2026-06-12',?,'وقود',20,20,'6200')", (self.kayak_activity,))
        report = db.daily_activity_net_report("KAYAKING", "2026-06-01", "2026-06-30", self.path)
        self.assertEqual(len(report["days"]), 2)
        self.assertEqual(report["days"][0]["revenue"], 500)
        self.assertEqual(report["days"][0]["captain_wages"], 80)
        self.assertEqual(report["days"][0]["net_revenue"], 400)
        self.assertEqual(report["totals"]["captain_wages"], 80)
        self.assertEqual(report["totals"]["net_revenue"], 700)

    def test_daily_activity_reports_are_available_in_financial_report_selector(self):
        source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        self.assertIn('"تقرير الكاياك اليومي","تقرير التجديف اليومي"', source)
        self.assertIn('db.daily_activity_net_report(code,date_from,date_to)', source)

    def test_expense_form_forces_activity_or_explicit_shared_cost_choice(self):
        source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        block = source[source.index("    def add_expense(self):"):source.index("    def add_collection(self):")]
        self.assertIn('"مصروف مشترك / غير موزع":None', block)
        self.assertIn('"نشاط المصروف / أو مصروف مشترك"', block)
        self.assertIn('if v.get("activity") not in amap:', block)
        self.assertIn('"مصروف مشترك / غير موزع"),', block)

    def test_source_expenses_without_posted_journal_are_flagged_not_silently_omitted(self):
        with db.get_connection(self.path) as c:
            missing_id = c.execute("INSERT INTO expenses(expense_date,description,amount,cash_amount,expense_account_code,created_by) VALUES('2026-06-20','مصروف قديم بلا قيد',75,75,'6200',?)", (self.user_id,)).lastrowid
            c.execute("INSERT INTO journal_entries(journal_date,transaction_type,reference_id,description,is_posted,created_by) VALUES('2026-06-21','EXPENSE',?,'قيد مصروف مرحل',1,?)", (missing_id, self.user_id))
        status = db.expense_journal_posting_status("2026-06-01", "2026-06-30", self.path)
        self.assertEqual(status["count"], 0)
        with db.get_connection(self.path) as c:
            missing_id = c.execute("INSERT INTO expenses(expense_date,description,amount,cash_amount,expense_account_code,created_by) VALUES('2026-06-22','مصروف غير مرحل',40,40,'6200',?)", (self.user_id,)).lastrowid
        status = db.expense_journal_posting_status("2026-06-01", "2026-06-30", self.path)
        self.assertEqual(status["count"], 1)
        self.assertEqual(status["rows"][0]["expense_id"], missing_id)
        self.assertEqual(status["unposted_total"], 40)
        self.assertEqual(status["missing_journal_count"], 1)

    def test_reports_selector_contains_requested_three_financial_options_and_compact_buttons(self):
        source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        self.assertIn('"تقارير التشغيل المباشر": [', source)
        self.assertIn('"تقرير الكاياك", "تقرير التجديف"', source)
        self.assertIn('"تقرير الإيرادات والمصروفات وصافي الربح/الخسارة"', source)
        self.assertIn('style="ReportAction.TButton"', source)
        self.assertIn('self.style.configure("ReportAction.TButton",font=("Segoe UI",9),padding=(4,2))', source)
        self.assertIn('db.rowing_net_revenue_report(date_from,date_to)', source)


if __name__ == "__main__":
    unittest.main()
