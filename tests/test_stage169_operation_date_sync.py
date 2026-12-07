from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")

class Stage169OperationDateSyncTests(unittest.TestCase):
    def test_kayak_recent_register_uses_selected_operation_date(self):
        self.assertIn('day_iso=parse_user_date(selected_day.get("value"),"تاريخ التشغيل").isoformat()', APP)
        self.assertIn('date(COALESCE(r.operation_date,r.revenue_date))=date(?)', APP)
        self.assertIn('recent_title.set(rtl_text(f"آخر إيرادات {activity_title} بتاريخ {display_user_date(day_iso)}"))', APP)

    def test_kayak_dashboard_and_recent_register_share_water_entry_date(self):
        self.assertIn('operation_date_var = vars_["date"]', APP)
        self.assertIn('date(COALESCE(r.operation_date,r.revenue_date))=date(?)', APP)
        self.assertIn('operation_date_var.trace_add("write",refresh_selected_operation_day)', APP)
        self.assertIn('selected_day["value"] = operation_date_var.get().strip()', APP)

    def test_switching_activity_resets_date_to_last_saved_operation_date(self):
        self.assertIn('selected_day["value"] = self.last_operation_date or date.today().isoformat()', APP)
        self.assertIn('current["code"] = code', APP)

    def test_release_version_is_consistent(self):
        version = (ROOT / "VERSION.txt").read_text().strip()
        installer = (ROOT / "installer" / "OarSailPro.iss").read_text(encoding="utf-8-sig")
        self.assertTrue(version)
        self.assertIn(f'#define MyAppVersion "{version}"', installer)
        self.assertIn('rtl_text(f"الإصدار {APP_VERSION} – المتكاملة")', APP)

if __name__ == "__main__":
    unittest.main()
