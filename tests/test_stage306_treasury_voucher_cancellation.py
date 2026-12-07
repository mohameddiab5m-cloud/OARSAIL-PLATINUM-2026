import sqlite3
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def make_voucher(path):
    db.initialize(path)
    return db.create_treasury_voucher({"voucher_type":"RECEIPT","voucher_date":"2026-11-20",
        "party_name":"طرف تجريبي","description":"سند اختبار للإلغاء","amount":275,
        "cash_account_code":"101","offset_account_code":"203"},None,path)


def test_cancel_voucher_preserves_original_and_deactivates_it(tmp_path):
    path=tmp_path/'treasury_cancel.sqlite'; item=make_voucher(path)
    result=db.cancel_treasury_voucher(item['voucher_id'],'2026-11-25','تسجيل تجريبي خاطئ',None,path)
    row=db.list_treasury_vouchers(path=path)[0]
    assert row['status']=='VOID'
    assert result['original_journal_id']==item['journal_id']
    con=sqlite3.connect(path)
    assert con.execute('SELECT is_posted FROM journal_entries WHERE journal_id=?',(item['journal_id'],)).fetchone()[0]==0
    assert result['reversal_journal_id'] is None
    assert con.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='REVERSAL'").fetchone()[0]==0
    con.close()


def test_cancel_voucher_requires_reason_and_prevents_duplicate(tmp_path):
    path=tmp_path/'treasury_cancel.sqlite'; item=make_voucher(path)
    try: db.cancel_treasury_voucher(item['voucher_id'],'2026-11-25',' ',None,path)
    except ValueError as exc: assert 'سبب إلغاء السند' in str(exc)
    else: raise AssertionError('empty reason accepted')
    db.cancel_treasury_voucher(item['voucher_id'],'2026-11-25','سبب واضح',None,path)
    try: db.cancel_treasury_voucher(item['voucher_id'],'2026-11-25','سبب آخر',None,path)
    except ValueError as exc: assert 'ملغى بالفعل' in str(exc)
    else: raise AssertionError('duplicate cancellation accepted')


def test_cancel_voucher_rejects_date_before_original(tmp_path):
    path=tmp_path/'treasury_cancel.sqlite'; item=make_voucher(path)
    try: db.cancel_treasury_voucher(item['voucher_id'],'2026-11-19','سبب',None,path)
    except ValueError as exc: assert 'يسبق تاريخ السند' in str(exc)
    else: raise AssertionError('backdated cancellation accepted')
