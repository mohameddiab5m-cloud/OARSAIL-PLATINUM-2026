import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def make_admin(path):
    with db.get_connection(path) as c:
        c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('stage315admin','مدير مرحلة 315','s','h','admin')")
        return c.execute("SELECT user_id FROM users WHERE username='stage315admin'").fetchone()[0]


def make_staff(path, wage_type='شهري', wage=3000):
    return db.add_staff_member({
        'full_name':f'موظف اختبار {wage_type}', 'staff_type':'موظف',
        'job_title':'إداري', 'wage_type':wage_type, 'agreed_wage':wage,
        'start_date':'2026-01-01'
    }, None, path)


def test_monthly_payroll_prorates_until_day_before_approved_exit(tmp_path):
    path=tmp_path/'monthly-exit-proration.sqlite'; db.initialize(path)
    admin=make_admin(path); staff=make_staff(path)
    settlement=db.create_staff_final_settlement({
        'staff_id':staff,'settlement_date':'2026-11-15','reason':'انتهاء خدمة',
        'benefits_amount':500
    },None,path)
    db.approve_staff_final_settlement(settlement,admin,path)
    payroll=db.create_staff_payroll({
        'period_from':'2026-11-01','period_to':'2026-11-30','payroll_date':'2026-11-30'
    },admin,path)
    line=db.get_staff_payroll_lines(payroll,path)[0]
    assert line['staff_id']==staff
    assert line['base_amount']==1400.0  # 14 of 30 calendar days


def test_daily_payroll_ignores_attendance_on_and_after_exit_date(tmp_path):
    path=tmp_path/'daily-exit-proration.sqlite'; db.initialize(path)
    admin=make_admin(path); staff=make_staff(path,'يومي',200)
    settlement=db.create_staff_final_settlement({
        'staff_id':staff,'settlement_date':'2026-11-15','reason':'انتهاء خدمة',
        'benefits_amount':500
    },None,path)
    db.approve_staff_final_settlement(settlement,admin,path)
    for day in ('2026-11-10','2026-11-14','2026-11-15','2026-11-16'):
        db.save_staff_attendance({'staff_id':staff,'attendance_date':day,'status':'حاضر'},None,path)
    payroll=db.create_staff_payroll({
        'period_from':'2026-11-01','period_to':'2026-11-30','payroll_date':'2026-11-30'
    },admin,path)
    line=db.get_staff_payroll_lines(payroll,path)[0]
    assert line['base_amount']==400.0


def test_exit_before_payroll_period_still_excludes_staff(tmp_path):
    path=tmp_path/'past-exit.sqlite'; db.initialize(path)
    admin=make_admin(path); staff=make_staff(path)
    settlement=db.create_staff_final_settlement({
        'staff_id':staff,'settlement_date':'2026-10-31','reason':'انتهاء خدمة',
        'benefits_amount':500
    },None,path)
    db.approve_staff_final_settlement(settlement,admin,path)
    import pytest
    with pytest.raises(ValueError,match='لا يوجد عاملون نشطون مؤهلون'):
        db.create_staff_payroll({'period_from':'2026-11-01','period_to':'2026-11-30'},admin,path)
