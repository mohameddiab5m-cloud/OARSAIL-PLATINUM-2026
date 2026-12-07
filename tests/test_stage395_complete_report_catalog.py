from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_stage395_report_catalog_contains_legacy_and_new_report_groups():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    catalog = source.split("report_catalog = {", 1)[1].split("report_center=", 1)[0]
    expected = (
        "قائمة الدخل", "قائمة المركز المالي", "ميزان المراجعة", "الأستاذ العام لكل حساب",
        "تقرير التحويلات بين الحسابات", "تقرير وفرها – الخدمات والعمولات والتحصيلات",
        "مطابقة المتدربين مع الإيرادات والتحصيل", "تقرير جميع الأجور والمرتبات والمصنعيات",
        "تقرير أجور الكباتن خلال الفترة — كاياك وتجديف", "سجل السلف والمبالغ المقدمة",
        "تقرير تسويات ومخالصات العاملين", "سجل صرف أجور كباتن الكاياك",
        "تقرير حصة أصحاب مراكب الكاياك", "سجل وإهلاك الأصول الثابتة", "حركة وتقييم المخزون",
        "أرصدة حسابات الأطراف", "مراجعة القيود وسلامة النظام",
    )
    for label in expected:
        assert label in catalog


def test_stage395_new_report_items_have_dedicated_routes():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    assert 'self.show_staff_advances_register()' in source
    assert 'self.show_staff_settlement_center()' in source
    assert 'self.show_paid_kayak_captain_wages()' in source
    assert 'self.show_captain_wage_balances(start.get(),end.get())' in source
    assert 'self.show_all_wages_report(start.get(),end.get())' in source


def test_stage395_version_identity():
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    installer = (ROOT / "installer" / "OarSailPro.iss").read_text(encoding="utf-8")
    assert (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip() == "71.9.181"
    assert "APP_STAGE = 406" in app
    assert 'return "71.9.181"' in app
    assert '#define MyAppVersion "71.9.181"' in installer
