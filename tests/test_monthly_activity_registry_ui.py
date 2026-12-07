from pathlib import Path
import unittest

APP = Path(__file__).resolve().parents[1] / "src" / "app.py"
DB = Path(__file__).resolve().parents[1] / "src" / "database.py"


class MonthlyActivityRegistryUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = APP.read_text(encoding="utf-8")
        cls.database = DB.read_text(encoding="utf-8")

    def test_reports_page_exposes_two_separate_monthly_registers(self):
        self.assertIn('text="الكاياك المسجل خلال الشهر"', self.app)
        self.assertIn('text="التجديف المسجل خلال الشهر"', self.app)
        self.assertIn('self.show_monthly_activity_registry("KAYAKING")', self.app)
        self.assertIn('self.show_monthly_activity_registry("ROWING")', self.app)

    def test_registry_shows_operation_and_recording_dates_and_exports(self):
        block = self.app[
            self.app.index("    def show_monthly_activity_registry(self, activity_code):"):
            self.app.index("    def show_activity_wage_ratio_report(")
        ]
        self.assertIn('"operation_date":"تاريخ العملية"', block)
        self.assertIn('"recorded_at":"تاريخ ووقت التسجيل"', block)
        self.assertIn('basis_var=tk.StringVar(value="تاريخ التسجيل")', block)
        self.assertIn('date_basis="recorded" if basis_var.get()=="تاريخ التسجيل" else "operation"', block)
        self.assertIn('self.export_treeview_xlsx(tree,report_title)', block)
        self.assertIn('self.print_treeview(tree,report_title)', block)
        self.assertIn('self.preview_treeview(tree,report_title)', block)

    def test_kayak_operation_rates_are_counted_as_paid_not_accrued(self):
        block = self.app[
            self.app.index("    def show_monthly_activity_registry(self, activity_code):"):
            self.app.index("    def show_activity_wage_ratio_report(")
        ]
        operation_loop = block[block.index('for row in data["operations"]:'):block.index('for row in data["accruals"]:')]
        accrual_loop = block[block.index('for row in data["accruals"]:'):block.index('for row in data["payments"]:')]
        # Kayak rates are paid at the moment the operation is recorded: the
        # operational assignment must increase paid wages and never an accrued
        # balance. Rowing monthly rates retain their separate payroll flow.
        self.assertNotIn('total_accrued+=wage', operation_loop)
        self.assertIn('total_paid+=rate_amount', accrual_loop)
        self.assertIn('total_accrued+=rate_amount', accrual_loop)
        self.assertIn('if code=="KAYAKING":', accrual_loop)
        self.assertIn('"remaining_amount":0', self.database)

    def test_registry_separates_accrued_wages_from_actual_payments(self):
        self.assertIn('"accruals": accruals', self.database)
        self.assertIn('"payments": payments', self.database)
        self.assertIn("p.wage_type='KAYAK_DAILY'", self.database)
        self.assertIn("p.wage_type='ROWING_MONTHLY'", self.database)
        self.assertIn("rs.created_at AS recorded_at", self.database)
        self.assertIn('date_basis="recorded"', self.database)
        self.assertIn("r.created_at AS recorded_at", self.database)


    def test_expense_register_shows_main_and_subcategory_columns(self):
        block = self.app[self.app.index('        elif kind=="expenses":'):self.app.index('        elif kind=="collections":')]
        self.assertIn('("main_category_name","البند الرئيسي",185)', block)
        self.assertIn('("sub_category_name","البند الفرعي",220)', block)
        self.assertIn('LEFT JOIN expense_main_categories m', block)
        self.assertIn('LEFT JOIN expense_subcategories sc', block)

    def test_monthly_registry_distinguishes_latest_revenue_from_latest_activity(self):
        block = self.app[self.app.index("    def show_monthly_activity_registry(self, activity_code):"):self.app.index("    def show_activity_wage_ratio_report(")]
        self.assertIn('data["latest_revenue"]', block)
        self.assertIn('آخر إيراد / اشتراك مسجل', block)


if __name__ == "__main__":
    unittest.main()
