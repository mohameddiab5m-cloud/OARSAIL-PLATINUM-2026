import sqlite3
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def admin_user(path):
    with db.get_connection(path) as c:
        c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('stage311admin','مدير اختبار','s','h','admin')")
        return c.execute("SELECT user_id FROM users WHERE username='stage311admin'").fetchone()[0]


def staff(path):
    return db.add_staff_member({"full_name":"عامل مرحلة 311","staff_type":"عامل","job_title":"فني","wage_type":"شهري","agreed_wage":3000,"start_date":"2026-01-01"},None,path)


def test_settlement_payment_requires_admin_approval(tmp_path):
    path=tmp_path/'approval.sqlite'; db.initialize(path); uid=admin_user(path); sid=staff(path)
    settlement=db.create_staff_final_settlement({"staff_id":sid,"settlement_date":"2026-11-30","reason":"انتهاء خدمة","benefits_amount":700},None,path)
    with pytest.raises(ValueError,match="اعتماد"):
        db.pay_staff_final_settlement({"settlement_id":settlement,"payment_date":"2026-11-30","amount":100,"payment_account_code":"101"},None,path)
    db.approve_staff_final_settlement(settlement,uid,path)
    result=db.pay_staff_final_settlement({"settlement_id":settlement,"payment_date":"2026-11-30","amount":100,"payment_account_code":"101"},uid,path)
    assert result['remaining']==600


def test_advance_offsets_cannot_be_used_twice(tmp_path):
    path=tmp_path/'offset.sqlite'; db.initialize(path); sid=staff(path)
    db.add_staff_advance({"advance_date":"2026-11-01","beneficiary_type":"عامل","beneficiary_name":"عامل مرحلة 311","amount":250,"payment_account_code":"101","staff_id":sid},None,path)
    first=db.create_staff_final_settlement({"staff_id":sid,"settlement_date":"2026-11-20","reason":"استقالة","benefits_amount":500,"advance_offset":200},None,path)
    assert db.get_staff_advance_balance(sid,path)['remaining']==50
    with pytest.raises(ValueError,match="يتجاوز"):
        db.create_staff_final_settlement({"staff_id":sid,"settlement_date":"2026-11-21","reason":"إنهاء خدمة","benefits_amount":500,"advance_offset":100},None,path)
    assert db.get_staff_advance_balance(sid,path)['offset']==200


def test_admin_only_settlement_approval(tmp_path):
    path=tmp_path/'nonadmin.sqlite'; db.initialize(path)
    with db.get_connection(path) as c:
        c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('stage311op','مشغل','s','h','operator')")
        uid=c.execute("SELECT user_id FROM users WHERE username='stage311op'").fetchone()[0]
    sid=staff(path)
    settlement=db.create_staff_final_settlement({"staff_id":sid,"settlement_date":"2026-11-30","reason":"انتهاء خدمة","benefits_amount":100},None,path)
    with pytest.raises(PermissionError): db.approve_staff_final_settlement(settlement,uid,path)
