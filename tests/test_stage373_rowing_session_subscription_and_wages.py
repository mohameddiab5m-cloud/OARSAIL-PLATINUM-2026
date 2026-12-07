import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
from security_adapter import create_first_admin


def _fixture(path):
    db.initialize(path)
    with db.get_connection(path) as c:
        create_first_admin(c, "stage373_admin", "مدير اختبار", "Stage373#StrongPassword")
        uid = int(c.execute("SELECT user_id FROM users WHERE username='stage373_admin'").fetchone()[0])
        kayak = int(c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()[0])
        rowing = int(c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='ROWING'").fetchone()[0])
        customer = int(c.execute("INSERT INTO customers(customer_name) VALUES('عميل التجديف 373')").lastrowid)
        c.execute("INSERT INTO customer_segments(customer_id,segment_code,source) VALUES(?,'ROWING','TEST')", (customer,))
        captain = int(c.execute("INSERT INTO captains(captain_name) VALUES('كابتن 373')").lastrowid)
    return uid, kayak, rowing, customer, captain


def test_kayak_all_collection_methods_and_paid_wages_match_once(tmp_path):
    path = tmp_path / "kayak-all-methods.sqlite"
    uid, kayak, _rowing, _customer, captain = _fixture(path)
    revenue_id = db.add_revenue({
        "revenue_date": "2026-11-28", "operation_date": "2026-11-28", "activity_id": kayak,
        "description": "إيراد كاياك بكل وسائل التحصيل", "customer_name": "عميل نقدي",
        "total_amount": 1000, "cash_amount": 100, "bank_amount": 200,
        "vodafone_amount": 300, "waffarha_amount": 400, "revenue_account_code": "402",
    }, uid, path)
    db.record_kayak_captain_rates(revenue_id, "Kayaking Ride", 1, [captain], uid, path, rate_value=90)
    # A separate historical cash payment for the same captain/day is independent;
    # the automatically linked 90 EGP voucher for the operation must not be added twice.
    with db.get_connection(path) as c:
        c.execute("""INSERT INTO captain_payments(payment_date,captain_id,wage_type,amount,payment_account_code,notes)
            VALUES('2026-11-28',?,'KAYAK_DAILY',200,'101','صرف مستقل غير مرتبط بعملية')""", (captain,))
    wage = db.captain_wage_period_summary("2026-11-01", "2026-11-30", path)
    captain_row = next(x for x in wage["kayak"] if x["captain_id"] == captain)
    assert captain_row["paid_amount"] == 290
    assert captain_row["remaining_amount"] == 0
    report = db.kayak_net_revenue_report("2026-11-01", "2026-11-30", 17, path)
    assert report["gross_revenue"] == 1000
    assert report["captain_wages_paid"] == 290
    assert report["captain_wages_accrued"] == 0
    assert report["net_revenue"] == 710
    ratio = db.activity_wage_ratio_report("2026-11-01", "2026-11-30", path)
    kayak_ratio = next(x for x in ratio["rows"] if x["activity"] == "الكاياك")
    assert kayak_ratio["income"] == 1000
    assert kayak_ratio["captain_wages"] == 290
    assert kayak_ratio["net_after_wages"] == 710


def test_rowing_one_session_is_account_401_and_package_is_404(tmp_path):
    path = tmp_path / "rowing-classification.sqlite"
    uid, _kayak, _rowing, customer, _captain = _fixture(path)
    one = db.add_subscription({
        "sale_date": "2026-11-28", "plan_id": 38, "customer_name": "عميل التجديف 373",
        "customer_id": customer, "amount": 200, "payment_method": "Cash",
    }, uid, path)
    package = db.add_subscription({
        "sale_date": "2026-11-28", "plan_id": 52, "customer_name": "عميل التجديف 373",
        "customer_id": customer, "amount": 700, "payment_method": "Cash",
    }, uid, path)
    with db.get_connection(path) as c:
        one_account = c.execute("SELECT jl.account_code FROM journal_entries je JOIN journal_lines jl USING(journal_id) WHERE je.transaction_type='SUBSCRIPTION' AND je.reference_id=? AND jl.credit>0", (one,)).fetchone()[0]
        package_account = c.execute("SELECT jl.account_code FROM journal_entries je JOIN journal_lines jl USING(journal_id) WHERE je.transaction_type='SUBSCRIPTION' AND je.reference_id=? AND jl.credit>0", (package,)).fetchone()[0]
    assert one_account == "401"
    assert package_account == "404"
    report = db.rowing_net_revenue_report("2026-11-01", "2026-11-30", path)
    assert report["session_revenue"] == 200
    assert report["subscription_revenue"] == 700
    assert report["gross_revenue"] == 900


def test_rowing_monthly_wages_are_deducted_from_all_rowing_revenue(tmp_path):
    path = tmp_path / "rowing-net.sqlite"
    uid, _kayak, rowing, customer, captain = _fixture(path)
    db.add_revenue({
        "revenue_date": "2026-11-28", "operation_date": "2026-11-28", "activity_id": rowing,
        "description": "سيشن تجديف مباشر", "customer_name": "عميل التجديف 373",
        "total_amount": 150, "cash_amount": 150, "revenue_account_code": "401",
    }, uid, path)
    db.add_subscription({
        "sale_date": "2026-11-28", "plan_id": 52, "customer_name": "عميل التجديف 373",
        "customer_id": customer, "amount": 700, "payment_method": "Cash",
    }, uid, path)
    with db.get_connection(path) as c:
        c.execute("INSERT INTO captain_payments(payment_date,captain_id,wage_type,amount,payment_account_code,notes) VALUES('2026-11-30',?,'ROWING_MONTHLY',300,'101','أجر نوفمبر')", (captain,))
    report = db.rowing_net_revenue_report("2026-11-01", "2026-11-30", path)
    assert report["session_revenue"] == 150
    assert report["subscription_revenue"] == 700
    assert report["gross_revenue"] == 850
    assert report["captain_wages_monthly_paid"] == 300
    assert report["net_after_monthly_wages"] == 550
    assert report["net_revenue"] == 550
    ratio = db.activity_wage_ratio_report("2026-11-01", "2026-11-30", path)
    rowing_ratio = next(x for x in ratio["rows"] if x["activity"] == "التجديف")
    assert rowing_ratio["income"] == 850
    assert rowing_ratio["captain_wages"] == 300
    assert rowing_ratio["net_after_wages"] == 550


def test_historical_rowing_session_price_is_preserved_without_plan_price_comparison(tmp_path):
    path = tmp_path / "rowing-price-history.sqlite"
    uid, _kayak, rowing, _customer, _captain = _fixture(path)
    revenue_id = db.add_revenue({
        "revenue_date": "2026-11-28", "operation_date": "2026-11-28", "activity_id": rowing,
        "description": "سعر سيشن تاريخي", "customer_name": "عميل",
        "total_amount": 700, "cash_amount": 700, "revenue_account_code": "401",
    }, uid, path)
    assert revenue_id
    with pytest.raises(ValueError, match="أكبر من سعر السيشن الواحد"):
        db.add_subscription({
            "sale_date": "2026-11-28", "plan_id": 52, "customer_name": "عميل",
            "amount": 100, "payment_method": "Cash",
        }, uid, path)
