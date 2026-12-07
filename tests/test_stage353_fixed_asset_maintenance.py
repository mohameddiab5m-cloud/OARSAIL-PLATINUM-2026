import sqlite3
import pytest
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def _asset(path):
    db.initialize(path)
    return db.register_fixed_asset({
        'asset_code': 'MNT-1', 'asset_name': 'قارب صيانة', 'category': 'قوارب',
        'quantity': 1, 'acquisition_date': '2020-01-01', 'acquisition_cost': 5000,
        'market_value': 5000, 'valuation_date': '2026-12-01',
        'residual_value': 0, 'useful_life_months': 120,
        'asset_account_code': '1501', 'depreciation_account_code': '1591',
        'depreciation_expense_account_code': '5600', 'posting_mode': 'OPEN',
    }, None, path)


def test_asset_maintenance_posts_expense_and_cash_and_report(tmp_path):
    path = tmp_path / 'maintenance.sqlite'
    asset = _asset(path)
    result = db.add_fixed_asset_maintenance({
        'asset_id': asset['asset_id'], 'service_date': '2026-11-15',
        'maintenance_type': 'REPAIR', 'description': 'إصلاح المحرك',
        'vendor_name': 'ورشة النيل', 'cost': 750,
        'expense_account_code': '5200', 'payment_account_code': '101',
    }, None, path)
    with sqlite3.connect(path) as con:
        lines = con.execute('SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=? ORDER BY line_id', (result['journal_id'],)).fetchall()
    assert lines == [('5200', 750.0, 0.0), ('101', 0.0, 750.0)]
    report = db.fixed_asset_maintenance_report(asset['asset_id'], path=path)
    assert report['count'] == 1
    assert report['total_cost'] == 750
    assert report['rows'][0]['vendor_name'] == 'ورشة النيل'


def test_maintenance_rejects_closed_period(tmp_path):
    path = tmp_path / 'closed.sqlite'
    asset = _asset(path)
    with sqlite3.connect(path) as con:
        con.execute("INSERT INTO accounting_periods(date_from,date_to,status) VALUES('2026-11-01','2026-11-30','CLOSED')")
    with pytest.raises(ValueError, match='فترة محاسبية مغلقة'):
        db.add_fixed_asset_maintenance({'asset_id': asset['asset_id'], 'service_date': '2026-11-15',
            'maintenance_type': 'REPAIR', 'description': 'إصلاح', 'cost': 100,
            'expense_account_code': '5200', 'payment_account_code': '101'}, None, path)


def test_maintenance_requires_active_asset_and_valid_expense_account(tmp_path):
    path = tmp_path / 'validation.sqlite'
    asset = _asset(path)
    with pytest.raises(ValueError, match='حساب مصروف الصيانة'):
        db.add_fixed_asset_maintenance({'asset_id': asset['asset_id'], 'service_date': '2026-11-15',
            'maintenance_type': 'REPAIR', 'description': 'إصلاح', 'cost': 100,
            'expense_account_code': '101', 'payment_account_code': '101'}, None, path)
