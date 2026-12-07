import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def test_staff_statement_totals_and_payments(tmp_path):
    path=tmp_path/'staff.sqlite'; db.initialize(path)
    sid=db.add_staff_member({'full_name':'موظف كشف','staff_type':'موظف','job_title':'إداري','wage_type':'شهري','agreed_wage':3000},None,path)
    pid=db.create_staff_payroll({'period_from':'2026-11-01','period_to':'2026-11-30'},None,path)
    line=db.get_staff_payroll_lines(pid,path)[0]
    db.pay_staff_payroll_line({'line_id':line['line_id'],'payment_date':'2026-11-30','amount':1000,'payment_account_code':'101'},None,path)
    report=db.get_staff_payroll_statement(sid,path=path)
    assert report['totals']=={'gross':3000.0,'deductions':0.0,'net':3000.0,'paid':1000.0,'remaining':2000.0}
    assert len(report['payments'])==1
    assert report['payments'][0]['amount']==1000


def test_staff_statement_date_filter(tmp_path):
    path=tmp_path/'staff.sqlite'; db.initialize(path)
    sid=db.add_staff_member({'full_name':'موظف فلترة','staff_type':'موظف','job_title':'إداري','wage_type':'شهري','agreed_wage':1000},None,path)
    db.create_staff_payroll({'period_from':'2026-10-01','period_to':'2026-10-31'},None,path)
    db.create_staff_payroll({'period_from':'2026-11-01','period_to':'2026-11-30'},None,path)
    report=db.get_staff_payroll_statement(sid,'2026-11-01','2026-11-30',path)
    assert len(report['payroll_lines'])==1
    assert report['payroll_lines'][0]['period_from']=='2026-11-01'


def test_attendance_rejects_invalid_time_format(tmp_path):
    path=tmp_path/'staff.sqlite'; db.initialize(path)
    sid=db.add_staff_member({'full_name':'عامل وقت','staff_type':'عامل','job_title':'عامل','wage_type':'يومي','agreed_wage':100},None,path)
    try:
        db.save_staff_attendance({'staff_id':sid,'attendance_date':'2026-11-30','status':'حاضر','check_in':'8:5','check_out':'16:00'},None,path)
    except ValueError as exc:
        assert 'HH:MM' in str(exc)
    else:
        raise AssertionError('invalid time format accepted')
