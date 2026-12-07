from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
DB = (ROOT / "src" / "database.py").read_text(encoding="utf-8")
import sys
sys.path.insert(0, str(ROOT / "src"))
import database as db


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
                  "تاريخ العملية", "العدد", "سعر الفرد", "مبلغ مباشر (ديكرت)"):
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
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "revenue-calculation.sqlite"
        db.initialize(path)
        with db.get_connection(path) as con:
            activity_id = con.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()[0]
        revenue_id = db.add_revenue({
            "revenue_date": "2026-11-28", "activity_id": activity_id,
            "description": "اختبار تفاصيل الحساب", "customer_name": "عميل اختبار",
            "total_amount": 100, "cash_amount": 100, "revenue_account_code": "402",
            "quantity": 4, "unit_price": 25,
        }, None, path)
        with db.get_connection(path) as con:
            row = con.execute("SELECT quantity,unit_price FROM revenues WHERE revenue_id=?", (revenue_id,)).fetchone()
            columns = {item[1] for item in con.execute("PRAGMA table_info(revenues)")}
        assert {"quantity", "unit_price"}.issubset(columns)
        assert (float(row["quantity"]), float(row["unit_price"])) == (4.0, 25.0)
