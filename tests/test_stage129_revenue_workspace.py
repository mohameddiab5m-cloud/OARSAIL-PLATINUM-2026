from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
DB = (ROOT / "src" / "database.py").read_text(encoding="utf-8")


def test_revenue_workspace_is_routed_as_its_own_page():
    assert 'elif kind == "revenues":' in APP
    assert "self.revenue_entry_page(page)" in APP
    assert "def revenue_entry_page(self, parent):" in APP


def test_approved_revenue_sources_are_present():
    for label in ("الكاياك", "التجديف", "الأرجوميتر", "SUP", "اليوجا",
                  "تأجير المراكب", "إيجار الجيم", "إيرادات أخرى"):
        assert label in APP


def test_kayak_screen_has_customer_booking_water_date_and_direct_amount():
    for label in ("نوع العميل", "العميل", "رقم الموبايل", "رقم الحجز",
                  "تاريخ نزول المياه", "العدد", "سعر الفرد", "مبلغ مباشر (ديكرت)"):
        assert label in APP


def test_platform_collection_choices_and_waffarha_commission_preview():
    for label in ("نقدي", "بنك", "وفرها", "طلبات", "Tribs"):
        assert label in APP
    assert "commission=round(waffarha*.10,2)" in APP
    assert "db.add_institutional_service" in APP


def test_rowing_session_uses_existing_attendance_subscription_and_captain_rate_engine():
    assert '("تسجيل سيشن", self.add_rowing_session' in APP
    assert '("تسجيل اشتراك", self.add_subscription' in APP
    assert '"add_rowing_session":"subscriptions"' in APP
    assert "لا يُنشأ قيد مديونية أثناء تسجيل الجلسات" in APP
    assert "db.rowing_monthly_payroll(month_label)" in APP


def test_revenue_backend_persists_calculation_details_when_supported():
    assert '("quantity", data.get("quantity"))' in DB
    assert '("unit_price", data.get("unit_price"))' in DB
    assert "PRAGMA table_info(revenues)" in DB
