import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import pytest


def make_admin(path):
    with db.get_connection(path) as c:
        c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('stage313admin','مدير مرحلة 313','s','h','admin')")
        return c.execute("SELECT user_id FROM users WHERE username='stage313admin'").fetchone()[0]


def make_staff(path):
    return db.add_staff_member({"full_name":"عامل اختبار 313","staff_type":"عامل","job_title":"فني","wage_type":"شهري","agreed_wage":3000,"start_date":"2026-01-01"},None,path)


def test_settlement_dossier_contains_payments_and_advance_allocation(tmp_path):
    path=tmp_path/'stage313.sqlite'; db.initialize(path)
    admin=make_admin(path); sid=make_staff(path)
    db.add_staff_advance({"advance_date":"2026-11-01","beneficiary_type":"عامل","beneficiary_name":"عامل اختبار 313","amount":150,"payment_account_code":"101","staff_id":sid},None,path)
    settlement=db.create_staff_final_settlement({"staff_id":sid,"settlement_date":"2026-11-30","reason":"انتهاء خدمة","benefits_amount":700,"advance_offset":100},None,path)
    db.approve_staff_final_settlement(settlement,admin,path)
    db.pay_staff_final_settlement({"settlement_id":settlement,"payment_date":"2026-11-30","amount":200,"payment_account_code":"101"},admin,path)
    report=db.get_staff_final_settlement_report(settlement,path)
    assert report['full_name']=='عامل اختبار 313'
    assert report['total_payments']==200
    assert report['remaining_amount']==400
    assert len(report['payments'])==1
    assert report['payments'][0]['receipt_no'].startswith('SET-PAY-')
    assert report['total_advance_offsets']==100
    assert report['advance_offsets'][0]['advance_id'] > 0


def test_missing_settlement_dossier_is_rejected(tmp_path):
    path=tmp_path/'missing.sqlite'; db.initialize(path)
    with pytest.raises(ValueError,match='غير موجودة'):
        db.get_staff_final_settlement_report(99999,path)
