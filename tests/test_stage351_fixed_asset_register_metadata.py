import sqlite3
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def test_fixed_asset_register_stores_location_condition_custodian_and_valuation_date(tmp_path):
    path = tmp_path / 'asset_metadata.sqlite'
    db.initialize(path)
    result = db.register_fixed_asset({
        'asset_code': 'AS-351', 'asset_name': 'قارب تدريب', 'category': 'قوارب',
        'quantity': 1, 'acquisition_date': '2019-04-03', 'acquisition_cost': 50000,
        'market_value': 62000, 'valuation_date': '2026-11-30',
        'location': 'مرسى الأكاديمية', 'condition_status': 'جيد', 'custodian': 'مسؤول المراكب',
        'residual_value': 0, 'useful_life_months': 120, 'asset_account_code': '1501',
        'depreciation_account_code': '1591', 'depreciation_expense_account_code': '5600',
        'posting_mode': 'OPEN', 'depreciation_start_date': '',
    }, None, path)
    with sqlite3.connect(path) as con:
        row = con.execute('SELECT valuation_date,location,condition_status,custodian,market_value FROM fixed_assets WHERE asset_id=?', (result['asset_id'],)).fetchone()
    assert row == ('2026-11-30', 'مرسى الأكاديمية', 'جيد', 'مسؤول المراكب', 62000.0)


def test_fixed_asset_metadata_update_does_not_change_acquisition_journal_or_cost(tmp_path):
    path = tmp_path / 'asset_metadata_edit.sqlite'
    db.initialize(path)
    result = db.register_fixed_asset({
        'asset_name': 'محرك اختبار', 'category': 'محركات', 'quantity': 1,
        'acquisition_date': '2020-01-01', 'acquisition_cost': 12000,
        'market_value': 11000, 'valuation_date': '2025-12-31',
        'asset_account_code': '1502', 'depreciation_account_code': '1591',
        'depreciation_expense_account_code': '5600', 'posting_mode': 'OPEN',
    }, None, path)
    db.update_fixed_asset_register(result['asset_id'], {
        'asset_name': 'محرك اختبار معدل', 'category': 'محركات', 'quantity': 1,
        'market_value': 10500, 'valuation_date': '2026-12-01',
        'location': 'المخزن', 'condition_status': 'يحتاج صيانة', 'custodian': 'أمين المخزن',
    }, None, path)
    with sqlite3.connect(path) as con:
        row = con.execute('SELECT acquisition_cost,acquisition_journal_id,market_value,valuation_date,location,condition_status,custodian FROM fixed_assets WHERE asset_id=?', (result['asset_id'],)).fetchone()
    assert row == (12000.0, result['journal_id'], 10500.0, '2026-12-01', 'المخزن', 'يحتاج صيانة', 'أمين المخزن')
