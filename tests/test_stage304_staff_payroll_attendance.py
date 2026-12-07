import tempfile
from pathlib import Path
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def fresh_db(tmp_path):
    path=tmp_path/'test.sqlite'
    db.initialize(path)
    return path


def test_staff_edit_attendance_payroll_and_partial_payment(tmp_path):
    path=fresh_db(tmp_path)
    sid=db.add_staff_member({"full_name":"عامل اختبار","staff_type":"عامل يومية","job_title":"عامل","wage_type":"يومي","agreed_wage":200,"start_date":"2026-11-01"},None,path)
    db.update_staff_member(sid,{"phone":"01000000000"},None,path)
    db.save_staff_attendance({"staff_id":sid,"attendance_date":"2026-11-29","status":"حاضر","check_in":"08:00","check_out":"16:00"},None,path)
    pid=db.create_staff_payroll({"period_from":"2026-11-01","period_to":"2026-11-30","payroll_date":"2026-11-30"},None,path)
    line=db.get_staff_payroll_lines(pid,path)[0]
    assert line['net_amount']==200
    paid=db.pay_staff_payroll_line({"line_id":line['line_id'],"payment_date":"2026-11-30","amount":100,"payment_account_code":"101"},None,path)
    assert paid['amount']==100
    line=db.get_staff_payroll_lines(pid,path)[0]
    assert line['paid_amount']==100
    payment=db.list_staff_payroll_payments(pid,path)[0]
    assert payment['receipt_no'].startswith('WAGE-')
    import sqlite3
    con=sqlite3.connect(path)
    debit,credit=con.execute('SELECT SUM(debit),SUM(credit) FROM journal_lines WHERE journal_id=?',(payment['journal_id'],)).fetchone()
    assert round(debit,2)==round(credit,2)==100.00
    assert con.execute("SELECT transaction_type FROM journal_entries WHERE journal_id=?",(payment['journal_id'],)).fetchone()[0]=='STAFF_PAYROLL_PAYMENT'
    con.close()


def test_payroll_rejects_overpayment_and_duplicate_period(tmp_path):
    path=fresh_db(tmp_path)
    sid=db.add_staff_member({"full_name":"موظف اختبار","staff_type":"موظف","job_title":"إداري","wage_type":"شهري","agreed_wage":5000},None,path)
    pid=db.create_staff_payroll({"period_from":"2026-11-01","period_to":"2026-11-30"},None,path)
    line=db.get_staff_payroll_lines(pid,path)[0]
    try:
        db.pay_staff_payroll_line({"line_id":line['line_id'],"payment_date":"2026-11-30","amount":5001,"payment_account_code":"101"},None,path)
    except ValueError as e:
        assert 'المتبقي' in str(e)
    else: raise AssertionError('overpayment accepted')
    try:
        db.create_staff_payroll({"period_from":"2026-11-01","period_to":"2026-11-30"},None,path)
    except ValueError as e:
        assert 'لهذه الفترة' in str(e)
    else: raise AssertionError('duplicate payroll accepted')

def test_monthly_salary_is_prorated_for_mid_month_start(tmp_path):
    path=fresh_db(tmp_path)
    db.add_staff_member({"full_name":"موظف نصف شهر","staff_type":"موظف","job_title":"إداري","wage_type":"شهري","agreed_wage":3000,"start_date":"2026-11-16"},None,path)
    pid=db.create_staff_payroll({"period_from":"2026-11-01","period_to":"2026-11-30"},None,path)
    line=db.get_staff_payroll_lines(pid,path)[0]
    assert line['base_amount']==1500.0
