import pytest
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def make_admin(path):
    with db.get_connection(path) as c:
        c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('stage314admin','مدير مرحلة 314','s','h','admin')")
        return c.execute("SELECT user_id FROM users WHERE username='stage314admin'").fetchone()[0]


def make_staff(path):
    return db.add_staff_member({"full_name":"عامل مرحلة 314","staff_type":"عامل","job_title":"فني","wage_type":"شهري","agreed_wage":3000,"start_date":"2026-01-01"},None,path)


def test_duplicate_final_settlement_is_blocked_without_double_accrual(tmp_path):
    path=tmp_path/'stage314.sqlite'; db.initialize(path)
    staff_id=make_staff(path)
    first=db.create_staff_final_settlement({"staff_id":staff_id,"settlement_date":"2026-11-30","reason":"انتهاء خدمة","benefits_amount":500},None,path)
    with pytest.raises(ValueError,match='مخالصة سابقة'):
        db.create_staff_final_settlement({"staff_id":staff_id,"settlement_date":"2026-11-30","reason":"مخالصة أخرى","benefits_amount":500},None,path)
    with db.get_connection(path) as c:
        assert c.execute("SELECT COUNT(*) FROM staff_final_settlements WHERE staff_id=?",(staff_id,)).fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='STAFF_FINAL_SETTLEMENT_ACCRUAL' AND reference_id=?",(first,)).fetchone()[0] == 1


def test_approved_exit_excludes_staff_from_later_payroll(tmp_path):
    path=tmp_path/'stage314-payroll.sqlite'; db.initialize(path)
    admin=make_admin(path); staff_id=make_staff(path)
    settlement=db.create_staff_final_settlement({"staff_id":staff_id,"settlement_date":"2026-11-15","reason":"انتهاء خدمة","benefits_amount":500},None,path)
    db.approve_staff_final_settlement(settlement,admin,path)
    with pytest.raises(ValueError,match='لا يوجد عاملون نشطون مؤهلون'):
        db.create_staff_payroll({"period_from":"2026-11-16","period_to":"2026-11-30","payroll_date":"2026-11-30"},admin,path)


def test_unapproved_draft_does_not_close_service_for_payroll(tmp_path):
    path=tmp_path/'stage314-draft.sqlite'; db.initialize(path)
    staff_id=make_staff(path)
    db.create_staff_final_settlement({"staff_id":staff_id,"settlement_date":"2026-11-15","reason":"مراجعة أولية","benefits_amount":500},None,path)
    payroll=db.create_staff_payroll({"period_from":"2026-11-16","period_to":"2026-11-30","payroll_date":"2026-11-30"},None,path)
    assert db.get_staff_payroll_lines(payroll,path)[0]['staff_id']==staff_id
