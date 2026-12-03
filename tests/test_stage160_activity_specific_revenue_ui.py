from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")


class Stage160ActivitySpecificRevenueUITests(unittest.TestCase):
    def test_recent_panel_is_reserved_before_expandable_workspace(self):
        recent = APP.index('recent_box.pack(side="bottom"')
        work = APP.index('work.pack(side="top"')
        self.assertLess(recent, work)

    def test_rowing_source_opens_unified_revenue_form_with_rowing_fields(self):
        start = APP.index('def show_form(code):')
        end = APP.index('activity = activity_by_code.get(code)', start)
        block = APP[start:end]
        self.assertNotIn('عمليات التجديف', block)
        self.assertIn('Every revenue source opens the unified revenue form', block)
        self.assertIn('"ROWING": ("تاريخ الإيراد / السيشن", "عدد المتدربين"', APP)
        self.assertIn('("تسجيل سيشن", self.add_rowing_session', APP)
        self.assertIn('("تسجيل اشتراك", self.add_subscription', APP)

    def test_activity_specific_field_labels_are_used(self):
        self.assertIn('"ERGOMETER": ("تاريخ الإيراد", "عدد مرات الاستخدام"', APP)
        self.assertIn('"SUP": ("تاريخ الإيراد / الاستخدام", "عدد الألواح"', APP)
        self.assertIn('"BOAT_RENTAL": ("تاريخ الإيراد / التأجير", "عدد المراكب"', APP)
        self.assertIn('add_field(qty_label, "qty"', APP)
        self.assertIn('add_field(unit_label, "unit"', APP)

    def test_customer_picker_is_not_limited_to_kayak_segment(self):
        customer_query = APP[APP.index('customers = con.execute('):APP.index('reservations = con.execute(')]
        self.assertNotIn("segment_code='KAYAK'", customer_query)

    def test_daily_totals_use_selected_activity_not_hardcoded_kayak(self):
        start = APP.index('def refresh_daily_dashboard')
        end = APP.index('operation_date_var.trace_add("write",refresh_selected_operation_day)', start)
        block = APP[start:end]
        self.assertIn('FROM revenues WHERE activity_id=? AND date(COALESCE(operation_date,revenue_date))=date(?)', block)
        self.assertNotIn("UPPER(a.activity_name)='KAYAKING'", block)
        self.assertIn('if code == "KAYAKING":', block)
        self.assertIn('if code == "ROWING":', block)

    def test_localized_activity_aliases_are_resolved(self):
        self.assertIn('"ايجار الجيم" in normalized', APP)
        self.assertIn('"ايرادات اخرى" in normalized', APP)


if __name__ == "__main__":
    unittest.main()
