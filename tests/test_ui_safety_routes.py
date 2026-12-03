import unittest
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")


class UISafetyRouteTests(unittest.TestCase):
    def test_fixed_assets_screen_offers_controlled_registration_and_editing(self):
        block = APP.split('elif kind=="assets":', 1)[1].split('elif kind=="journal":', 1)[0]
        self.assertIn('self.add_asset', block)
        self.assertIn('self.edit_selected_fixed_asset_metadata', block)
        self.assertIn('acquisition_journal_id', block)

    def test_fixed_asset_entrypoint_uses_accounting_service_and_permissions(self):
        block = APP.split('    def add_asset(self):', 1)[1].split('    def edit_selected_fixed_asset_metadata(self):', 1)[0]
        self.assertIn('self.authorize("fixed_assets", "create")', block)
        self.assertIn('db.register_fixed_asset', block)
        self.assertNotIn('INSERT INTO fixed_assets', block)
        self.assertNotIn('UPDATE fixed_assets', block)

    def test_sensitive_management_entrypoints_check_permissions(self):
        for method in ('manage_equipment', 'manage_customers', 'manage_captains'):
            block = APP.split(f'    def {method}(self):', 1)[1].split('    def ', 1)[0]
            with self.subTest(method=method):
                self.assertTrue('self.can_write()' in block or 'self.authorize("settings","create")' in re.sub(r'\s+', '', block))
        for method, route in (('manage_accounts', 'settings'), ('manage_activities', 'settings'),
                              ('manage_categories', 'settings'), ('manage_plans', 'settings'),
                              ('edit_branding', 'settings')):
            block = APP.split(f'    def {method}(self):', 1)[1].split('    def ', 1)[0]
            with self.subTest(method=method):
                self.assertIn(f'self.authorize("{route}","create")', re.sub(r'\s+', '', block))

    def test_report_export_uses_current_entries_not_run_local_variables(self):
        self.assertIn("def selected_report_range():", APP)
        self.assertIn("def export_selected_range():", APP)
        self.assertIn('("تصدير ميزان المراجعة CSV",export_selected_range)', APP)
        self.assertIn("action_specs=[", APP)
        self.assertNotIn("command=lambda:self.export_tb(date_from.isoformat(),date_to.isoformat())", APP)

    def test_report_scope_selection_dispatches_all_reports(self):
        block = APP.split('    def reports_tab(self,parent):', 1)[1].split('    def show_activity_wage_ratio_report(self):', 1)[0]
        self.assertIn('def on_report_scope_selected(_event=None):', block)
        self.assertIn('self.show_waffarha_receivables_report(start.get(), end.get())', block)
        self.assertIn('                run()', block)
        self.assertIn('scope_combo.bind("<<ComboboxSelected>>", on_report_scope_selected)', block)

    def test_required_workspace_handlers_exist(self):
        for handler in ("add_reservation", "add_operation_permit", "add_revenue",
                        "add_subscription", "add_expense", "add_collection",
                        "add_captain_payment", "add_transfer", "add_refund",
                        "add_attendance", "reports_tab", "settings_tab"):
            self.assertIn(f"def {handler}(", APP)


if __name__ == "__main__":
    unittest.main()
