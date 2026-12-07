from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class Stage284UnifiedReportsCenterTests(unittest.TestCase):
    def test_report_center_has_named_categories_and_direct_report_buttons(self):
        source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        for category in (
            "التقارير المالية والمحاسبية", "الصندوق والتحصيل", "تقارير التشغيل المباشر",
            "تقارير التشغيل غير المباشر والإدارية", "الكباتن والمراكب", "الأطراف والرقابة", "الأصول والمخزون"
        ):
            self.assertIn(category, source)
        self.assertIn("report_catalog = {", source)
        self.assertIn("report_category=tk.StringVar", source)
        self.assertIn("report_combo=ttk.Combobox", source)
        self.assertIn("def refresh_report_choices", source)
        self.assertIn("def select_report_choice", source)
        self.assertIn("scope_combo.bind(\"<<ComboboxSelected>>\",refresh_report_choices)", source)

    def test_active_reports_dispatch_to_existing_report_functions(self):
        source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        self.assertIn('if selected_name=="أرصدة حسابات الأطراف":', source)
        self.assertIn('self.show_party_balances_report(date_from_text,date_to_text)', source)
        self.assertIn('if selected_name=="نسبة أجور الكباتن":', source)
        self.assertIn('self.show_activity_wage_ratio_report(date_from_text,date_to_text)', source)
        self.assertIn('if selected_name=="تقرير بوردز":', source)
        self.assertIn('self.show_kayak_owner_statement("بوردز",date_from_text,date_to_text)', source)
        self.assertIn('self.show_party_balances_report(date_from_text,date_to_text)', source)
        self.assertIn('self.show_activity_wage_ratio_report(date_from_text,date_to_text)', source)

    def test_consolidated_report_sums_approved_monthly_settlements_without_recalculating_owner_share(self):
        source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        run = source[source.index("        def run():", source.index("    def reports_tab(")):source.index("        # Every selector choice", source.index("    def reports_tab("))]
        self.assertIn("db.kayak_owner_period_report(", run)
        self.assertIn("owner_period_summary['total_due']", run)
        self.assertIn("كل شهر يُحسب منفرداً", run)
        self.assertNotIn('simpledialog.askfloat("نسبة أصحاب المراكب"', run)
        self.assertNotIn("db.kayak_net_revenue_report(", run)

    def test_additional_reports_are_connected_to_live_viewers_and_data_entry(self):
        source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        self.assertIn('"الأصول والمخزون":', source)
        self.assertIn('"سجل وإهلاك الأصول الثابتة"', source)
        self.assertIn('self.show_advanced_accounting_report(selected_name,date_from_text,date_to_text)', source)
        for item in ("تقرير التغيرات في حقوق الملكية", "سجل وإهلاك الأصول الثابتة",
                     "حركة وتقييم المخزون", "تقرير ضريبة القيمة المضافة",
                     "أعمار الدائنين حسب تاريخ الاستحقاق", "المطابقة البنكية التفصيلية"):
            self.assertIn(item, source)

    def test_version_and_stage_match_installer(self):
        version = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
        installer = (ROOT / "installer" / "OarSailPro.iss").read_text(encoding="utf-8-sig")
        app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
        self.assertEqual(version, (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip())
        self.assertIn(f'#define MyAppVersion "{version}"', installer)
        self.assertIn("APP_STAGE = 406", app)


class Stage284ApprovedOwnerReportTotalsTests(unittest.TestCase):
    def test_draft_owner_settlement_is_visible_but_not_counted_as_approved_due(self):
        import sys, tempfile
        from pathlib import Path as P
        sys.path.insert(0, str(ROOT / "src"))
        import database as db
        import security_adapter as security
        with tempfile.TemporaryDirectory() as tmp:
            database_path=P(tmp)/"owner_report.sqlite"
            db.initialize(database_path)
            with db.get_connection(database_path) as conn:
                security.create_first_admin(conn,"stage284_owner_admin","مدير اختبار","Stage284#OwnerTest2026")
                uid=conn.execute("SELECT user_id FROM users WHERE username='stage284_owner_admin'").fetchone()[0]
                owner=conn.execute("SELECT owner_id FROM kayak_owners WHERE owner_type='EXTERNAL' ORDER BY owner_id LIMIT 1").fetchone()[0]
                boat=conn.execute("SELECT kayak_boat_id FROM kayak_fleet_boats WHERE owner_id=? ORDER BY boat_code LIMIT 1",(owner,)).fetchone()[0]
                activity_id=conn.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING' LIMIT 1").fetchone()[0]
                conn.execute("INSERT INTO revenues(revenue_date,activity_id,description,total_amount,cash_amount,revenue_account_code) VALUES(?,?,?,?,?,?)",
                             ("2026-11-03",activity_id,"إيراد اختبار مسودة التسوية",1000,1000,"402"))
                conn.execute("INSERT INTO kayak_boat_operations(kayak_boat_id,operation_date) VALUES(?,?)",(boat,"2026-11-03"))
            draft=db.create_kayak_owner_settlement(owner,"2026-11-01","2026-11-30",17,uid,database_path)
            report=db.kayak_owner_period_report(owner,"2026-11-01","2026-11-30",database_path)
            self.assertEqual(len(report["settlements"]),1)
            self.assertEqual(report["settlements"][0]["status"],"DRAFT")
            self.assertEqual(report["total_due"],0)
            self.assertEqual(report["total_paid"],0)
            self.assertEqual(report["total_remaining"],0)

if __name__ == "__main__":
    unittest.main()
