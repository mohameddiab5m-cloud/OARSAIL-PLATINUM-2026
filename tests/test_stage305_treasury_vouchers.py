import sqlite3
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def test_general_receipt_and_payment_are_numbered_and_balanced(tmp_path):
    path=tmp_path/'treasury.sqlite'; db.initialize(path)
    receipt=db.create_treasury_voucher({"voucher_type":"RECEIPT","voucher_date":"2026-11-30","party_name":"طرف اختبار","description":"تحصيل غير تشغيلي","amount":250,"cash_account_code":"101","offset_account_code":"203"},None,path)
    payment=db.create_treasury_voucher({"voucher_type":"PAYMENT","voucher_date":"2026-11-30","party_name":"مورد اختبار","description":"سداد التزام","amount":100,"cash_account_code":"101","offset_account_code":"203"},None,path)
    assert receipt['voucher_no'].startswith('REC-2026-')
    assert payment['voucher_no'].startswith('PAY-2026-')
    con=sqlite3.connect(path)
    for item,expected in [(receipt,250),(payment,100)]:
        d,c=con.execute('SELECT SUM(debit),SUM(credit) FROM journal_lines WHERE journal_id=?',(item['journal_id'],)).fetchone()
        assert round(d,2)==round(c,2)==expected
    con.close()
    assert len(db.list_treasury_vouchers(path=path))==2


def test_general_voucher_rejects_cash_as_offset_and_zero(tmp_path):
    path=tmp_path/'treasury.sqlite'; db.initialize(path)
    base={"voucher_type":"RECEIPT","voucher_date":"2026-11-30","party_name":"طرف","description":"بيان","amount":10,"cash_account_code":"101","offset_account_code":"102"}
    try: db.create_treasury_voucher(base,None,path)
    except ValueError as e: assert 'حسابات وسائل التحصيل' in str(e)
    else: raise AssertionError('cash offset accepted')
    base['offset_account_code']='203'; base['amount']=0
    try: db.create_treasury_voucher(base,None,path)
    except ValueError as e: assert 'أكبر من صفر' in str(e)
    else: raise AssertionError('zero voucher accepted')
