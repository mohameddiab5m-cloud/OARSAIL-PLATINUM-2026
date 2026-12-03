import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as security


def test_boat_counts_and_days_are_intersected_with_positive_kayak_revenue_days():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "stage357.sqlite"
        db.initialize(path)
        with db.get_connection(path) as conn:
            security.create_first_admin(conn, "stage357_admin", "مدير", "Stage357StrongPass#2026")
            user_id = conn.execute("SELECT user_id FROM users WHERE username='stage357_admin'").fetchone()[0]
            activity_id = conn.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()[0]
            boards_id = conn.execute("SELECT owner_id FROM kayak_owners WHERE owner_type='EXTERNAL' AND owner_name LIKE '%بوردز%' LIMIT 1").fetchone()[0]
            boats = conn.execute("SELECT kayak_boat_id,owner_id FROM kayak_fleet_boats ORDER BY boat_code").fetchall()
            # Revenue days are Nov 10 and Nov 20; Nov 5 operations must be ignored.
            for day in ("2026-11-10", "2026-11-20"):
                conn.execute("INSERT INTO revenues(revenue_date,activity_id,description,total_amount,cash_amount,revenue_account_code) VALUES(?,?,?,?,?,?)",
                             (day, activity_id, "إيراد كاياك", 50000, 50000, "402"))
            for boat in boats:
                conn.execute("INSERT INTO kayak_boat_operations(kayak_boat_id,operation_date) VALUES(?,?)", (boat["kayak_boat_id"], "2026-11-05"))
            # Only 20 boats operated on the two revenue days; 12 are Boards boats.
            boards_boats = [boat for boat in boats if int(boat["owner_id"]) == int(boards_id)][:12]
            academy_boats = [boat for boat in boats if int(boat["owner_id"]) != int(boards_id)][:8]
            for boat in boards_boats + academy_boats:
                for day in ("2026-11-10", "2026-11-20"):
                    conn.execute("INSERT INTO kayak_boat_operations(kayak_boat_id,operation_date) VALUES(?,?)", (boat["kayak_boat_id"], day))
        summary = db.kayak_owner_month_summary("2026-11-01", "2026-11-30", path)
        assert summary["kayak_operating_days"] == 2
        assert summary["fleet_boats_used_count"] == 20
        assert summary["total_operating_boat_days"] == 40
        result = db.create_kayak_owner_settlement(boards_id, "2026-11-01", "2026-11-30", 17, user_id, path,
                                                   total_boat_count=20, owner_boat_count=12, operating_days=2)
        assert result["total_boat_count_snapshot"] == 20
        assert result["owner_boat_count_snapshot"] == 12
        assert result["operating_days_snapshot"] == 2
        assert result["owner_operating_boat_days"] == 24
        assert result["due_amount"] == 10200.00


def test_settlement_refuses_to_estimate_when_boat_usage_was_not_logged_on_revenue_days():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "stage357_missing_ops.sqlite"
        db.initialize(path)
        with db.get_connection(path) as conn:
            security.create_first_admin(conn, "stage357_admin", "مدير", "Stage357StrongPass#2026")
            user_id = conn.execute("SELECT user_id FROM users WHERE username='stage357_admin'").fetchone()[0]
            activity_id = conn.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()[0]
            boards_id = conn.execute("SELECT owner_id FROM kayak_owners WHERE owner_type='EXTERNAL' AND owner_name LIKE '%بوردز%' LIMIT 1").fetchone()[0]
            conn.execute("INSERT INTO revenues(revenue_date,activity_id,description,total_amount,cash_amount,revenue_account_code) VALUES('2026-11-10',?,'إيراد',10000,10000,'402')", (activity_id,))
            # Operation exists on another day only; it cannot be used in this settlement.
            boat_id = conn.execute("SELECT kayak_boat_id FROM kayak_fleet_boats WHERE owner_id=? LIMIT 1", (boards_id,)).fetchone()[0]
            conn.execute("INSERT INTO kayak_boat_operations(kayak_boat_id,operation_date) VALUES(?, '2026-11-09')", (boat_id,))
        try:
            db.create_kayak_owner_settlement(boards_id, "2026-11-01", "2026-11-30", 17, user_id, path)
        except ValueError as exc:
            assert "سجّل المراكب المستخدمة" in str(exc)
        else:
            raise AssertionError("settlement must not estimate boats without operations on revenue days")


def test_compact_form_displays_automatic_net_revenue_and_editable_verified_actual_counts():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    start = source.index("def open_kayak_owner_settlement_form")
    end = source.index("def show_kayak_owner_statement", start)
    block = source[start:end]
    assert '"صافي الإيراد",net_var' in block
    assert '"أيام وجود إيراد كاياك"' in block
    assert 'widget.configure(state="normal")' in block
    assert 'counts_edited.__setitem__(0,True)' in block
    assert 'عدد المراكب الفعلي وفق سجل التشغيل' in block
    assert 'persist_owner_bank' not in block


def test_approval_pays_full_owner_share_immediately_from_cash_only():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "stage357_cash.sqlite"
        db.initialize(path)
        with db.get_connection(path) as conn:
            security.create_first_admin(conn, "stage357_admin", "مدير", "Stage357StrongPass#2026")
            user_id = conn.execute("SELECT user_id FROM users WHERE username='stage357_admin'").fetchone()[0]
            activity_id = conn.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING'").fetchone()[0]
            boards_id = conn.execute("SELECT owner_id FROM kayak_owners WHERE owner_type='EXTERNAL' AND owner_name LIKE '%بوردز%' LIMIT 1").fetchone()[0]
            boats = conn.execute("SELECT kayak_boat_id,owner_id FROM kayak_fleet_boats").fetchall()
            conn.execute("INSERT INTO revenues(revenue_date,activity_id,description,total_amount,cash_amount,revenue_account_code) VALUES('2026-11-30',?,'إيراد الشهر',100000,100000,'402')", (activity_id,))
            for boat in boats:
                conn.execute("INSERT INTO kayak_boat_operations(kayak_boat_id,operation_date) VALUES(?, '2026-11-30')", (boat["kayak_boat_id"],))
        draft = db.create_kayak_owner_settlement(boards_id, "2026-11-01", "2026-11-30", 17, user_id, path)
        result = db.approve_and_pay_kayak_owner_settlement(draft["settlement_id"], "2026-11-30", user_id, path)
        assert result["payment_account_code"] == "101"
        assert result["paid_amount"] == draft["due_amount"]
        assert result["remaining_amount"] == 0
        with db.get_connection(path) as conn:
            settlement = conn.execute("SELECT status,journal_id FROM kayak_owner_settlements WHERE settlement_id=?", (draft["settlement_id"],)).fetchone()
            payment = conn.execute("SELECT amount,payment_account_code FROM kayak_owner_payments WHERE settlement_id=?", (draft["settlement_id"],)).fetchone()
            lines = conn.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=?", (result["payment_journal_id"],)).fetchall()
        assert settlement["status"] == "APPROVED"
        assert payment["payment_account_code"] == "101"
        assert payment["amount"] == draft["due_amount"]
        assert {row["account_code"] for row in lines} == {"101", draft["account_code"]}
        assert round(sum(row["debit"] for row in lines), 2) == round(sum(row["credit"] for row in lines), 2)
