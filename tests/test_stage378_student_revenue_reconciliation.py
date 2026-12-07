from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def test_student_revenue_reconciliation_separates_direct_sessions_and_subscriptions(tmp_path):
    path = tmp_path / "student_reconcile.sqlite"
    db.initialize(path)
    with db.get_connection(path) as c:
        rowing = c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='ROWING' LIMIT 1").fetchone()
        assert rowing
        c.execute("""INSERT INTO revenues(revenue_date,activity_id,description,customer_name,total_amount,
            cash_amount,revenue_account_code) VALUES(?,?,?,?,?,?,?)""",
            ("2026-11-08", rowing[0], "Session", "مونيكا", 600, 600, "401"))
        c.execute("""INSERT INTO revenues(revenue_date,activity_id,description,customer_name,total_amount,
            cash_amount,revenue_account_code) VALUES(?,?,?,?,?,?,?)""",
            ("2026-11-10", rowing[0], "Session", "مونيكا", 250, 250, "401"))
        plan = c.execute("SELECT plan_id FROM subscription_plans WHERE sessions_count=1 ORDER BY plan_id LIMIT 1").fetchone()
        if plan:
            c.execute("""INSERT INTO subscription_sales(sale_date,plan_id,customer_name,amount,payment_method,
                payment_account_code) VALUES(?,?,?,?,?,?)""",
                ("2026-11-01", plan[0], "مونيكا", 300, "Cash", "101"))
    result = db.student_revenue_reconciliation_report("2026-11-01", "2026-11-30", path)
    monica = next(x for x in result["rows"] if x["customer_name"] == "مونيكا")
    assert monica["direct_session_amount"] == 850
    assert monica["subscription_amount"] == 300
    assert monica["sessions_purchased"] == 1
    assert monica["total_collected"] == 1150
    assert result["totals"]["total_collected"] == 1150


def test_student_reconciliation_is_in_report_catalog_and_uses_named_account_labels():
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    assert '"مطابقة المتدربين مع الإيرادات والتحصيل"' in app
    assert 'db.student_revenue_reconciliation_report(date_from,date_to)' in app
    assert 'line(f"إيراد — {item[\'account_name\']}",item["balance"])' in app
    assert 'line(f"مصروف — {item[\'account_name\']}",item["balance"])' in app
