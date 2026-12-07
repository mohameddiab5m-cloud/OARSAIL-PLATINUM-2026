import sqlite3
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def test_final_settlement_deductions_reduce_expense_and_payable(tmp_path):
    path=tmp_path/'stage310.sqlite'
    db.initialize(path)
    staff_id=db.add_staff_member({"full_name":"موظف اختبار خصومات","staff_type":"موظف","job_title":"إداري","wage_type":"شهري","agreed_wage":5000,"start_date":"2026-01-01"},None,path)
    settlement_id=db.create_staff_final_settlement({"staff_id":staff_id,"settlement_date":"2026-11-30","reason":"انتهاء خدمة","benefits_amount":1000,"deductions_amount":150,"advance_offset":0},None,path)
    con=sqlite3.connect(path)
    rows=con.execute("SELECT transaction_type,journal_id FROM journal_entries WHERE reference_id=? AND transaction_type LIKE 'STAFF_FINAL_SETTLEMENT%' ORDER BY journal_id",(settlement_id,)).fetchall()
    assert {r[0] for r in rows} == {'STAFF_FINAL_SETTLEMENT_ACCRUAL','STAFF_FINAL_SETTLEMENT_DEDUCTION'}
    for _,jid in rows:
        debit,credit=con.execute("SELECT SUM(debit),SUM(credit) FROM journal_lines WHERE journal_id=?",(jid,)).fetchone()
        assert round(debit,2)==round(credit,2)
    payable=con.execute("SELECT SUM(debit),SUM(credit) FROM journal_lines jl JOIN journal_entries je USING(journal_id) WHERE je.reference_id=? AND jl.account_code='208'",(settlement_id,)).fetchone()
    assert round(payable[1]-payable[0],2)==850
    expense=con.execute("SELECT SUM(debit)-SUM(credit) FROM journal_lines jl JOIN journal_entries je USING(journal_id) WHERE je.reference_id=? AND jl.account_code='5105'",(settlement_id,)).fetchone()[0]
    assert round(expense,2)==850
    con.close()


def test_settlement_ui_offers_account_selection():
    from pathlib import Path
    app=(Path(__file__).resolve().parents[1]/'src'/'app.py').read_text(encoding='utf-8')
    assert 'اختيار حساب صرف المخالصة' in app
    assert 'win.wait_window(account_dialog)' in app
