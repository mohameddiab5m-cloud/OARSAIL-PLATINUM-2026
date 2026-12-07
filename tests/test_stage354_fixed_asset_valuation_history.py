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
        'asset_code': 'VAL-354', 'asset_name': 'قارب تقييم', 'category': 'قوارب',
        'quantity': 1, 'acquisition_date': '2018-05-10', 'acquisition_cost': 40000,
        'market_value': 42000, 'valuation_date': '2020-01-01',
        'asset_account_code': '1501', 'depreciation_account_code': '1591',
        'depreciation_expense_account_code': '5600', 'posting_mode': 'OPEN',
    }, None, path)


def test_initial_asset_market_value_is_saved_to_valuation_history(tmp_path):
    path = tmp_path / 'initial_valuation.sqlite'
    asset = _asset(path)
    report = db.fixed_asset_valuation_report(asset['asset_id'], path=path)
    assert report['count'] == 1
    assert report['rows'][0]['market_value'] == 42000
    assert report['rows'][0]['valuation_date'] == '2020-01-01'
    assert report['rows'][0]['valuation_basis'] == 'INITIAL_REGISTRATION'


def test_market_value_edits_append_history_without_changing_acquisition_journal(tmp_path):
    path = tmp_path / 'valuation_history.sqlite'
    asset = _asset(path)
    db.update_fixed_asset_register(asset['asset_id'], {
        'asset_name': 'قارب تقييم', 'category': 'قوارب', 'quantity': 1,
        'market_value': 39000, 'valuation_date': '2024-06-30',
        'valuation_basis': 'تقييم سوقي', 'appraiser_name': 'خبير مستقل',
    }, None, path)
    db.update_fixed_asset_register(asset['asset_id'], {
        'asset_name': 'قارب تقييم', 'category': 'قوارب', 'quantity': 1,
        'market_value': 36500, 'valuation_date': '2026-11-30',
        'valuation_basis': 'عرض سعر سوقي', 'appraiser_name': 'شركة معدات بحرية',
    }, None, path)
    report = db.fixed_asset_valuation_report(asset['asset_id'], path=path)
    assert report['count'] == 3
    assert [r['market_value'] for r in report['rows']] == [36500, 39000, 42000]
    assert report['rows'][0]['appraiser_name'] == 'شركة معدات بحرية'
    with sqlite3.connect(path) as con:
        row = con.execute('SELECT acquisition_cost,acquisition_journal_id,market_value,valuation_date FROM fixed_assets WHERE asset_id=?', (asset['asset_id'],)).fetchone()
    assert row == (40000.0, asset['journal_id'], 36500.0, '2026-11-30')


def test_valuation_report_filters_historical_dates(tmp_path):
    path = tmp_path / 'valuation_filter.sqlite'
    asset = _asset(path)
    db.update_fixed_asset_register(asset['asset_id'], {
        'asset_name': 'قارب تقييم', 'category': 'قوارب', 'quantity': 1,
        'market_value': 39000, 'valuation_date': '2024-06-30',
    }, None, path)
    report = db.fixed_asset_valuation_report(asset['asset_id'], '2023-01-01', '2025-01-01', path)
    assert report['count'] == 1
    assert report['rows'][0]['market_value'] == 39000


def test_market_value_change_requires_valid_valuation_date(tmp_path):
    path = tmp_path / 'valuation_date_required.sqlite'
    asset = _asset(path)
    with pytest.raises(ValueError, match='تاريخ التقييم مطلوب'):
        db.update_fixed_asset_register(asset['asset_id'], {
            'asset_name': 'قارب تقييم', 'category': 'قوارب', 'quantity': 1,
            'market_value': 38000,
        }, None, path)
    report = db.fixed_asset_valuation_report(asset['asset_id'], path=path)
    assert report['count'] == 1


def test_metadata_only_save_does_not_create_duplicate_valuation(tmp_path):
    path = tmp_path / 'metadata_no_duplicate.sqlite'
    asset = _asset(path)
    db.update_fixed_asset_register(asset['asset_id'], {
        'asset_name': 'قارب بعد تحديث الاسم', 'category': 'قوارب', 'quantity': 1,
        'market_value': 42000, 'valuation_date': '2020-01-01',
        'location': 'المرسى',
    }, None, path)
    report = db.fixed_asset_valuation_report(asset['asset_id'], path=path)
    assert report['count'] == 1
