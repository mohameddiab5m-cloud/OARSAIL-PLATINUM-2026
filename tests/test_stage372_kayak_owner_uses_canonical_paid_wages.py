from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
from security_adapter import create_first_admin


def test_owner_net_deducts_unmatched_historical_cash_wage_but_not_duplicate_operation_voucher(tmp_path):
    path = tmp_path / "stage372-owner-wages.sqlite"
    db.initialize(path)
    with db.get_connection(path) as conn:
        create_first_admin(conn, "stage372_admin", "مدير اختبار", "Stage372#StrongPassword")
        uid = int(conn.execute("SELECT user_id FROM users WHERE username='stage372_admin'").fetchone()[0])
        captain = int(conn.execute("INSERT INTO captains(captain_name) VALUES('كابتن اختبار 372')").lastrowid)
        kayak = int(conn.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()[0])

    revenue_id = db.add_revenue({
        "revenue_date": "2026-11-28", "operation_date": "2026-11-28", "activity_id": kayak,
        "description": "تشغيل كاياك اختبار", "customer_name": "عميل اختبار", "total_amount": 600,
        "cash_amount": 600, "revenue_account_code": "402",
    }, uid, path)
    # The operation rate is automatically paid and posts its own KAYAK_DAILY voucher.
    db.record_kayak_captain_rates(revenue_id, "Kayaking Ride", 1, [captain], uid, path,
                                 rate_value=90, pay_immediately=False)

    # A separate historical cash voucher with no matching operation must still be
    # included in paid wages and deducted from kayak net revenue / owner settlement.
    with db.get_connection(path) as conn:
        conn.execute("""INSERT INTO captain_payments
            (payment_date,captain_id,wage_type,amount,notes,created_by,payment_account_code)
            VALUES('2026-11-29',?,'KAYAK_DAILY',200,'صرف تاريخي غير مرتبط بعملية',?,'101')""",
            (captain, uid))

    summary = db.captain_wage_period_summary("2026-11-01", "2026-11-30", path)
    captain_row = next(r for r in summary["kayak"] if r["captain_id"] == captain)
    assert captain_row["paid_amount"] == 290.0
    assert captain_row["remaining_amount"] == 0.0

    net_report = db.kayak_net_revenue_report("2026-11-01", "2026-11-30", 17, path)
    assert net_report["captain_wages_paid"] == 290.0
    assert net_report["net_revenue"] == 310.0

    month_context = db.kayak_owner_month_summary("2026-11-01", "2026-11-30", path)
    assert month_context["captain_wages_paid"] == 290.0
    assert month_context["net_revenue"] == 310.0


def test_stage372_release_identity_is_consistent():
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    installer = (ROOT / "installer" / "OarSailPro.iss").read_text(encoding="utf-8-sig")
    version = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
    assert version == "71.9.181"
    assert "APP_STAGE = 406" in app
    assert 'return "71.9.181"' in app
    assert '#define MyAppVersion "71.9.181"' in installer
    assert 'AppVersion=71.9.181' in installer


def test_same_day_independent_cash_payment_is_not_mistaken_for_matching_operation_voucher(tmp_path):
    path = tmp_path / "stage372-same-day-independent-wage.sqlite"
    db.initialize(path)
    with db.get_connection(path) as conn:
        create_first_admin(conn, "stage372_same_day", "مدير اختبار", "Stage372#StrongPassword")
        uid = int(conn.execute("SELECT user_id FROM users WHERE username='stage372_same_day'").fetchone()[0])
        captain = int(conn.execute("INSERT INTO captains(captain_name) VALUES('كابتن نفس اليوم')").lastrowid)
        kayak = int(conn.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()[0])
    revenue_id = db.add_revenue({
        "revenue_date": "2026-11-28", "operation_date": "2026-11-28", "activity_id": kayak,
        "description": "تشغيل كاياك", "customer_name": "عميل", "total_amount": 600,
        "cash_amount": 600, "revenue_account_code": "402",
    }, uid, path)
    db.record_kayak_captain_rates(revenue_id, "Kayaking Ride", 1, [captain], uid, path,
                                 rate_value=90, pay_immediately=False)
    with db.get_connection(path) as conn:
        # Exact 90 EGP voucher duplicates the operation rate and must be paired once.
        conn.execute("""INSERT INTO captain_payments
            (payment_date,captain_id,wage_type,amount,notes,created_by,payment_account_code)
            VALUES('2026-11-28',?,'KAYAK_DAILY',90,'سند مطابق للريت',?,'101')""", (captain, uid))
        # A different independent 200 EGP cash payment on the same day must remain included.
        conn.execute("""INSERT INTO captain_payments
            (payment_date,captain_id,wage_type,amount,notes,created_by,payment_account_code)
            VALUES('2026-11-28',?,'KAYAK_DAILY',200,'صرف تاريخي مستقل في نفس اليوم',?,'101')""", (captain, uid))
    summary = db.captain_wage_period_summary("2026-11-28", "2026-11-28", path)
    captain_row = next(r for r in summary["kayak"] if r["captain_id"] == captain)
    assert captain_row["paid_amount"] == 290.0
    assert captain_row["remaining_amount"] == 0.0
    net_report = db.kayak_net_revenue_report("2026-11-28", "2026-11-28", 17, path)
    assert net_report["captain_wages_paid"] == 290.0
    assert net_report["net_revenue"] == 310.0
