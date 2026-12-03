from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "app.py"
DB = ROOT / "src" / "database.py"


class Stage124OperationalWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = APP.read_text(encoding="utf-8")
        cls.database = DB.read_text(encoding="utf-8")

    def block(self, start, end):
        return self.app[self.app.index(start):self.app.index(end)]

    def test_revenue_expense_and_captain_payment_share_last_saved_date(self):
        for start, end in (
            ("    def add_revenue(self):", "    def add_refund(self):"),
            ("    def add_expense(self):", "    def add_collection(self):"),
            ("    def add_captain_payment(self):", "    def add_transfer(self):"),
        ):
            self.assertIn("self.last_operation_date", self.block(start, end))
        save_block = self.block("    def dialog(self,title,fields,handler,width=860):", "    def refresh_current(self):")
        self.assertIn("handler(values)", save_block)
        self.assertIn("self._remember_operation_date(values, fields)", save_block)
        self.assertIn("return FormDialog(self,title,fields,save,width=width)", save_block)

    def test_last_operation_date_is_persisted_in_app_settings(self):
        self.assertIn("setting_key='last_operation_date'", self.app)
        self.assertIn("setting_key,setting_value", self.app)
        self.assertIn("self.last_operation_date=value", self.app)

    def test_expense_form_requires_main_then_dependent_subcategory(self):
        block = self.block("    def add_expense(self):", "    def add_collection(self):")
        self.assertIn('("main_category","البند الرئيسي (اكتب للبحث)","combo_editable"', block)
        self.assertIn('("sub_category","البند الفرعي (اكتب للبحث)","combo_editable"', block)
        self.assertIn("def update_subcategories(_event=None):", block)
        self.assertIn('main_widget.bind("<<ComboboxSelected>>",update_subcategories)', block)
        self.assertIn("sub_maps.get(main_id,{})", block)
        self.assertIn('"main_category_id":cat["main_category_id"]', block)
        self.assertIn('"sub_category_id":cat["sub_category_id"]', block)

    def test_non_expense_classifications_are_routed_not_posted_as_expenses(self):
        block = self.block("    def add_expense(self):", "    def add_collection(self):")
        for classification in ("CAPTAIN_WAGE", "ASSET", "ADVANCE", "TRANSFER"):
            self.assertIn(classification, block)
        self.assertIn("لم يتم إنشاء أي قيد", block)

    def test_kayak_owner_share_uses_monthly_actual_boat_days_and_adjustable_rate(self):
        self.assertIn('def _kayak_owner_month_context(', self.database)
        self.assertIn('def create_kayak_owner_settlement(', self.database)
        self.assertIn('context["total_operating_boat_days"]', self.database)
        self.assertIn('owner_days*pct/100', self.database)
        self.assertIn('def show_kayak_owner_statement(', self.app)
        self.assertIn('تقرير حصة أصحاب مراكب الكاياك', self.app)
        self.assertIn('تقرير بوردز', self.app)
        # The old report no longer prompts for aggregate manual boat counts or
        # calculates owner share from cash-only revenue; it refers users to monthly settlements.
        kayak_block = self.app[self.app.index('            elif scope_name=="تقرير الكاياك":'):self.app.index('            elif scope_name in ("تقرير الكاياك اليومي"')]
        self.assertIn('total_amount', kayak_block)
        self.assertIn('جميع وسائل التحصيل', kayak_block)
        self.assertIn('تسوية الشهرية', kayak_block)
        self.assertNotIn('askinteger("توزيع حصة ملاك الكاياك"', kayak_block)
        self.assertIn('"تقرير التجديف"', self.app)
        self.assertIn('"تقرير الإيرادات والمصروفات وصافي الربح/الخسارة"', self.app)


if __name__ == "__main__":
    unittest.main()
