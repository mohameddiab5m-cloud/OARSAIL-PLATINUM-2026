import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def _admin(path):
    with db.get_connection(path) as c:
        c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('stage316admin','مدير اختبار 316','s','h','admin')")
        return c.execute("SELECT user_id FROM users WHERE username='stage316admin'").fetchone()[0]


def test_staff_advance_settlement_approval_and_partial_payments_reconcile(tmp_path):
    path = tmp_path / 'stage316-lifecycle.sqlite'
    db.initialize(path)
    admin = _admin(path)
    staff_id = db.add_staff_member({
        'full_name': 'موظف دورة كاملة', 'staff_type': 'موظف', 'job_title': 'إداري',
        'wage_type': 'شهري', 'agreed_wage': 3000, 'start_date': '2026-01-01'
    }, admin, path)

    advance_id = db.add_staff_advance({
        'staff_id': staff_id, 'advance_date': '2026-11-01', 'beneficiary_type': 'موظف',
        'beneficiary_name': 'موظف دورة كاملة', 'amount': 500,
        'payment_account_code': '101', 'notes': 'سلفة اختبار'
    }, admin, path)

    settlement_id = db.create_staff_final_settlement({
        'staff_id': staff_id, 'settlement_date': '2026-11-15', 'reason': 'انتهاء خدمة',
        'benefits_amount': 2000, 'deductions_amount': 200, 'advance_offset': 500
    }, admin, path)

    # Net settlement = 2,000 - 200 - 500 = 1,300 EGP.
    dossier = db.get_staff_final_settlement_report(settlement_id, path)
    assert dossier['net_amount'] == 1300
    assert dossier['total_advance_offsets'] == 500
    assert dossier['remaining_amount'] == 1300

    import pytest
    with pytest.raises(ValueError, match='يجب اعتماد المخالصة'):
        db.pay_staff_final_settlement({
            'settlement_id': settlement_id, 'amount': 800,
            'payment_date': '2026-11-16', 'payment_account_code': '101'
        }, admin, path)

    db.approve_staff_final_settlement(settlement_id, admin, path)
    first = db.pay_staff_final_settlement({
        'settlement_id': settlement_id, 'amount': 800,
        'payment_date': '2026-11-16', 'payment_account_code': '101'
    }, admin, path)
    second = db.pay_staff_final_settlement({
        'settlement_id': settlement_id, 'amount': 500,
        'payment_date': '2026-11-17', 'payment_account_code': '101'
    }, admin, path)
    assert first['remaining'] == 500
    assert second['remaining'] == 0

    balance = db.get_staff_advance_balance(staff_id, path)
    assert balance['total'] == 500
    assert balance['offset'] == 500
    assert balance['remaining'] == 0

    with db.get_connection(path) as c:
        # Every journal generated in this lifecycle is balanced.
        unbalanced = c.execute('''
            SELECT journal_id FROM journal_lines GROUP BY journal_id
            HAVING ROUND(SUM(debit)-SUM(credit),2) <> 0
        ''').fetchall()
        assert not unbalanced

        # The settlement liability is fully cleared after the two payments.
        liability = c.execute('''
            SELECT ROUND(COALESCE(SUM(debit),0)-COALESCE(SUM(credit),0),2)
            FROM journal_lines WHERE account_code='208'
        ''').fetchone()[0]
        assert liability == 0

        # The advance control is cleared by settlement offset, while the cash
        # account reflects the original advance and the two settlement payments.
        advance_control = c.execute('''
            SELECT ROUND(COALESCE(SUM(credit),0)-COALESCE(SUM(debit),0),2)
            FROM journal_lines WHERE account_code='220'
        ''').fetchone()[0]
        assert advance_control == 0

    assert advance_id > 0
