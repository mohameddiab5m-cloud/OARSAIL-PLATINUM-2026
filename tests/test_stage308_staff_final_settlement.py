import sqlite3
import pytest
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def test_staff_linked_advance_and_final_settlement(tmp_path):
    path=tmp_path/'stage308.sqlite'
    db.initialize(path)
    staff_id=db.add_staff_member({"full_name":"موظف تسوية","staff_type":"موظف","job_title":"إداري","wage_type":"شهري","agreed_wage":5000,"start_date":"2026-01-01"},None,path)
    db.add_staff_advance({"advance_date":"2026-11-01","beneficiary_type":"موظف","beneficiary_name":"موظف تسوية","amount":100,"payment_account_code":"101","staff_id":staff_id},None,path)
    assert db.get_staff_advance_balance(staff_id,path)["remaining"]==100.0
    settlement_id=db.create_staff_final_settlement({"staff_id":staff_id,"settlement_date":"2026-11-30","reason":"انتهاء خدمة","benefits_amount":500,"deductions_amount":50,"advance_offset":100},None,path)
    row=db.list_staff_final_settlements(staff_id,path)[0]
    assert row['settlement_id']==settlement_id and row['net_amount']==350
    with db.get_connection(path) as c:
        c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('stage308admin','مدير','s','h','admin')")
        admin_id=c.execute("SELECT user_id FROM users WHERE username='stage308admin'").fetchone()[0]
    db.approve_staff_final_settlement(settlement_id,admin_id,path)
    payment=db.pay_staff_final_settlement({"settlement_id":settlement_id,"payment_date":"2026-11-30","amount":350,"payment_account_code":"101"},admin_id,path)
    assert payment['remaining']==0
    assert db.list_staff_final_settlements(staff_id,path)[0]['status']=='مكتمل'
    con=sqlite3.connect(path)
    for jid, in con.execute("SELECT journal_id FROM journal_entries WHERE transaction_type LIKE 'STAFF_FINAL_SETTLEMENT%'"):
        debit,credit=con.execute("SELECT SUM(debit),SUM(credit) FROM journal_lines WHERE journal_id=?",(jid,)).fetchone()
        assert round(debit,2)==round(credit,2)
    con.close()


def test_final_settlement_rejects_advance_offset_above_balance(tmp_path):
    path=tmp_path/'stage308b.sqlite'; db.initialize(path)
    staff_id=db.add_staff_member({"full_name":"عامل","staff_type":"عامل","job_title":"عامل","wage_type":"شهري","agreed_wage":1000},None,path)
    with pytest.raises(ValueError):
        db.create_staff_final_settlement({"staff_id":staff_id,"settlement_date":"2026-11-30","reason":"مخالصة","benefits_amount":500,"advance_offset":1},None,path)
