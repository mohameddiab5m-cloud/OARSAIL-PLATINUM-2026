import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")


def test_all_nine_revenue_tiles_open_direct_entry_forms():
    start = APP.index("        def show_form(code):")
    end = APP.index("            # Stage364:", start)
    block = APP[start:end]
    for code in ("KAYAKING", "ROWING", "ERGOMETER", "SUP", "YOGA", "LANCH", "BOAT_RENTAL", "GYM_RENT", "OTHER"):
        assert f'"{code}"' in block
    assert "self.open_direct_activity_registration(code)" in block


def test_all_direct_forms_have_persistent_fields_and_register_actions():
    start = APP.index("    def open_direct_activity_registration(")
    end = APP.index("    def daily_operations_page(", start)
    block = APP[start:end]
    for label in (
        "تاريخ العملية", "اسم العميل / الجهة / المستفيد", "رقم الموبايل",
        "ربط بحجز مسبق", "توزيع التحصيل", "عمولة وفرها 10%",
        "إجمالي قبل الخصم", "ملاحظات", "سجل الإيرادات المسجلة",
        "تعديل المحدد", "حذف العملية المحددة", "طباعة السجل", "Excel", "PDF",
    ):
        assert label in block
    assert "quantity_var" in block and "unit_price_var" in block
    assert "self.open_kayak_captain_rate_dialog" in block
    assert "if is_kayak:" in block


def test_direct_workspace_has_nonblank_stable_landing_panel():
    assert 'نماذج الإيرادات المباشرة' in APP
    assert 'جميع الحقول ثابتة داخل النموذج' in APP
    assert 'form_panel.after_idle(lambda: show_form("ERGOMETER"))' not in APP


def test_every_activity_accepts_direct_revenue_and_posts_to_its_own_account(tmp_path):
    path = tmp_path / "stage370_direct_revenue.sqlite"
    db.initialize(path)
    from security_adapter import create_first_admin
    with db.get_connection(path) as conn:
        create_first_admin(conn, "direct370", "مدير اختبار", "Direct370Pass#Strong")
        user_id = int(conn.execute("SELECT user_id FROM users WHERE username='direct370'").fetchone()[0])
        customers = {}
        for code in ("KAYAKING", "ROWING", "ERGOMETER", "SUP", "LANCH", "BOAT_RENTAL", "GYM_RENT", "OTHER", "YOGA"):
            if code in ("KAYAKING", "ROWING", "ERGOMETER", "SUP", "LANCH"):
                activity = conn.execute("SELECT activity_id,revenue_account_code FROM activities WHERE UPPER(activity_name)=? AND is_active=1", (code,)).fetchone()
            else:
                key = {"BOAT_RENTAL": "%إيجار مراكب%", "GYM_RENT": "%إيجار الجيم%", "OTHER": "%إيرادات أخرى%", "YOGA": "%يوجا%"}[code]
                activity = conn.execute("SELECT activity_id,revenue_account_code FROM activities WHERE activity_name LIKE ? AND is_active=1", (key,)).fetchone()
            assert activity, code
            customer_name = "عميل " + code
            conn.execute("INSERT INTO customers(customer_name) VALUES(?)", (customer_name,))
            customer_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
            customers[code] = (int(activity["activity_id"]), str(activity["revenue_account_code"]), customer_id)

    for index, (code, (activity_id, account_code, customer_id)) in enumerate(customers.items(), start=1):
        amount = 100 + index
        result = db.add_reception_revenue({
            "operation_date": "2026-12-03",
            "customer_id": customer_id,
            "customer_name": "عميل " + code,
            "activity_id": activity_id,
            "participants": 2,
            "total_amount": amount,
            "operation_type": "اختبار نموذج مباشر " + code,
            "description": "اختبار نموذج مباشر " + code,
            "notes": "اختبار Stage370",
            "cash_amount": amount,
            "bank_amount": 0,
            "vodafone_amount": 0,
            "waffarha_amount": 0,
        }, user_id, path)
        with db.get_connection(path) as conn:
            revenue = conn.execute("SELECT activity_id,revenue_account_code,total_amount FROM revenues WHERE revenue_id=?", (result["revenue_id"],)).fetchone()
            posted = conn.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='REVENUE' AND reference_id=? AND is_posted=1", (result["revenue_id"],)).fetchone()[0]
        assert int(revenue["activity_id"]) == activity_id
        assert str(revenue["revenue_account_code"]) == account_code
        assert float(revenue["total_amount"]) == amount
        assert posted == 1
