import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
from security_adapter import create_first_admin


def _fixture(path):
    db.initialize(path)
    with db.get_connection(path) as conn:
        create_first_admin(conn, "stage371_admin", "مدير اختبار", "Stage371#StrongPassword")
        uid = int(conn.execute("SELECT user_id FROM users WHERE username='stage371_admin'").fetchone()[0])
        captain = int(conn.execute("INSERT INTO captains(captain_name) VALUES('كابتن 371')").lastrowid)
        kayak = int(conn.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()[0])
        return uid, captain, kayak


def test_reporting_details_filters_kayak_rates_by_operation_date(tmp_path):
    path = tmp_path / "period-filter.sqlite"
    uid, captain, kayak = _fixture(path)
    for day, amount in (("2026-11-28", 90), ("2026-12-01", 180)):
        rid = db.add_revenue({
            "revenue_date": day, "operation_date": day, "activity_id": kayak,
            "description": "تشغيل كاياك", "customer_name": "عميل", "total_amount": 600,
            "cash_amount": 600, "revenue_account_code": "402",
        }, uid, path)
        db.record_kayak_captain_rates(rid, "Kayaking Ride", 1, [captain], uid, path,
                                     rate_value=amount, pay_immediately=False)

    november = db.reporting_details("2026-11-01", "2026-11-30", path)
    december = db.reporting_details("2026-12-01", "2026-12-31", path)
    oct_before = db.reporting_details("2026-10-01", "2026-10-31", path)
    nrow = next(r for r in november["kayak_captains"] if r["captain_id"] == captain)
    drow = next(r for r in december["kayak_captains"] if r["captain_id"] == captain)
    assert (nrow["kayak_operations"], nrow["kayak_paid"]) == (1, 90.0)
    assert (drow["kayak_operations"], drow["kayak_paid"]) == (1, 180.0)
    assert oct_before["kayak_captains"] == []


def test_kayak_is_always_paid_and_matching_voucher_is_not_counted_twice(tmp_path):
    path = tmp_path / "instant-paid.sqlite"
    uid, captain, kayak = _fixture(path)
    rid = db.add_revenue({
        "revenue_date": "2026-11-28", "operation_date": "2026-11-28", "activity_id": kayak,
        "description": "تشغيل كاياك", "customer_name": "عميل", "total_amount": 500,
        "cash_amount": 500, "revenue_account_code": "402",
    }, uid, path)
    db.record_kayak_captain_rates(rid, "Kayaking Ride", 1, [captain], uid, path,
                                 rate_value=90, pay_immediately=False)
    # An old standalone PAY row for the same captain/date represents the same
    # immediate cash payout; it must not become a second wage in the period report.
    with db.get_connection(path) as conn:
        conn.execute("INSERT INTO captain_payments(payment_date,captain_id,wage_type,amount,payment_account_code,notes) VALUES('2026-11-28',?,'KAYAK_DAILY',90,'101','سند قديم مطابق لنفس التشغيل')", (captain,))
    summary = db.captain_wage_period_summary("2026-11-28", "2026-11-28", path)
    row = next(r for r in summary["kayak"] if r["captain_id"] == captain)
    assert row["paid_amount"] == 90.0
    assert row["remaining_amount"] == 0.0
    assert row["payment_status"] == "مدفوع فورًا مع التشغيل"
    assert summary["totals"]["kayak_paid"] == 90.0


def test_transfer_and_external_rental_reports_return_detailed_period_totals(tmp_path):
    path = tmp_path / "register-reports.sqlite"
    uid, _captain, kayak = _fixture(path)
    # Fund the cash account before making an internal cash-to-bank transfer.
    db.add_revenue({
        "revenue_date": "2026-11-28", "activity_id": kayak,
        "description": "إيراد تمويل اختبار", "customer_name": "عميل", "total_amount": 1200,
        "cash_amount": 1200, "revenue_account_code": "402",
    }, uid, path)
    transfer_id = db.add_transfer({
        "transfer_date": "2026-11-28", "from_account_code": "101", "to_account_code": "102",
        "amount": 500, "fee_amount": 0, "description": "تحويل اختبار",
    }, uid, path)
    transfer_report = db.transfers_report("2026-11-01", "2026-11-30", path)
    assert transfer_report["count"] == 1
    assert transfer_report["amount_total"] == 500.0
    assert transfer_report["rows"][0]["transfer_id"] == transfer_id

    expense_id = db.add_boat_rental_expense({
        "expense_date": "2026-11-28", "lessor_name": "مؤجر اختبار", "lessor_phone": "01000000000",
        "boat_type": "كاياك", "boat_count": 2, "hourly_rate": 100, "rental_hours": 2,
        "rental_start": "09:00", "rental_end": "11:00", "rental_cost": 400,
        "cash_amount": 400, "bank_amount": 0, "vodafone_amount": 0, "other_bank_amount": 0,
    }, uid, path)
    rental_report = db.external_boat_rental_report("2026-11-01", "2026-11-30", path)
    assert rental_report["count"] == 1
    assert rental_report["rental_total"] == 400.0
    assert rental_report["rows"][0]["expense_id"] == expense_id


def test_asset_exit_permit_and_return_minutes_are_linked_without_financial_posting(tmp_path):
    path = tmp_path / "asset-exit.sqlite"
    uid, _captain, _kayak = _fixture(path)
    result = db.add_asset_exit_permit({
        "exit_date": "2026-11-28", "exit_time": "09:15", "receiving_entity": "جهة اختبار",
        "receiver_name": "مستلم الاختبار", "national_id": "12345678901234",
        "contact_phone": "01000000000", "job_title": "مسؤول تشغيل", "purpose": "فعالية رياضية",
        "destination": "النادي", "usage_duration": "3 ساعات",
        "items": [{"item_type": "BOAT", "item_description": "مركب تجديف 1", "quantity": 1,
                   "specifications": "مجدافان وسترة", "condition_at_exit": "سليم"}],
    }, uid, path)
    assert result["items_count"] == 1
    details = db.asset_exit_permit_details(result["permit_id"], path)
    item_id = details["items"][0]["item_id"]
    returned = db.record_asset_exit_return(result["permit_id"], {
        "return_date": "2026-11-28", "return_time": "12:20", "return_received_by": "مسؤول العهدة",
        "return_receiver_name": "مستلم الاختبار", "return_condition_summary": "عاد سليماً",
        "conditions": {str(item_id): "سليم كما خرج"},
    }, uid, path)
    assert returned["status"] == "RETURNED"
    assert db.asset_exit_permit_details(result["permit_id"], path)["permit"]["status"] == "RETURNED"
    with db.get_connection(path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type IN ('ASSET_EXIT','ASSET_RETURN')").fetchone()[0] == 0


def test_comprehensive_report_uses_canonical_wages_not_only_cash_voucher_rows():
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    assert 'wage_total=float(wage_summary["totals"]["paid_amount"])' in app
    assert "قيمة سندات الصرف المسجلة بجدول المدفوعات (للمراجعة فقط ولا تُضاف مرة ثانية)" in app
    assert "رصيد أجور كاياك مستحق: 0.00 ج.م" in app
    assert "kayak_operations" in app


def test_stage373_release_identity_is_consistent():
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    installer = (ROOT / "installer" / "OarSailPro.iss").read_text(encoding="utf-8")
    assert (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip() == "71.9.181"
    assert 'APP_STAGE = 406' in app
    assert 'return "71.9.181"' in app
    assert '#define MyAppVersion "71.9.181"' in installer
    assert 'AppVersion=71.9.181' in installer


def test_transport_allowance_correction_updates_source_expense_and_journal_dates(tmp_path):
    path = tmp_path / "transport-date-correction.sqlite"
    uid, _captain, _kayak = _fixture(path)
    created = db.add_transport_allowance({
        "allowance_type": "بدل انتقال", "beneficiary_name": "أحمد عتيق",
        "allowance_date": "2026-12-01", "reason": "شراء قطع غيار ماتور اللنش",
        "amount": 100, "payment_account_code": "101",
    }, uid, path)
    corrected = db.correct_transport_allowance_date(created["transport_id"], "2026-11-28", uid, path)
    assert corrected["old_date"] == "2026-12-01"
    assert corrected["new_date"] == "2026-11-28"
    with db.get_connection(path) as conn:
        source_date = conn.execute("SELECT allowance_date FROM transport_allowance_details WHERE transport_id=?", (created["transport_id"],)).fetchone()[0]
        expense_date = conn.execute("SELECT expense_date FROM expenses WHERE expense_id=?", (created["expense_id"],)).fetchone()[0]
        journal_date = conn.execute("SELECT journal_date FROM journal_entries WHERE transaction_type='EXPENSE' AND reference_id=?", (created["expense_id"],)).fetchone()[0]
    assert source_date == expense_date == journal_date == "2026-11-28"


def test_approved_forms_hub_exposes_all_nine_direct_revenue_models():
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    hub = app.split("def approved_forms_hub", 1)[1].split("def logout", 1)[0]
    for code in ("KAYAKING", "ROWING", "ERGOMETER", "SUP", "YOGA", "LANCH", "BOAT_RENTAL", "GYM_RENT", "OTHER"):
        assert f'open_direct_activity_registration("{code}")' in hub


def test_stage371_report_catalog_has_transfer_rental_exit_and_core_financial_reports():
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    catalog = app.split("report_catalog = {", 1)[1].split("report_center=", 1)[0]
    for title in ("تقرير التحويلات بين الحسابات", "تقرير إيجار المراكب من الغير",
                  "سجل أذون خروج المراكب والمعدات ومحاضر العودة", "قائمة المركز المالي",
                  "ميزان المراجعة", "الأستاذ العام لكل حساب", "تقرير التغيرات في حقوق الملكية",
                  "نسبة أجور الكباتن", "تقرير حصة أصحاب مراكب الكاياك"):
        assert title in catalog
