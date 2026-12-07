import sqlite3
import pytest
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def _asset(path, cost=1000):
    db.initialize(path)
    return db.register_fixed_asset({
        'asset_code': 'DISP-1', 'asset_name': 'قارب مستبعد', 'category': 'قوارب',
        'quantity': 1, 'acquisition_date': '2018-01-01', 'acquisition_cost': cost,
        'market_value': cost, 'valuation_date': '2026-12-01',
        'residual_value': 0, 'useful_life_months': 120,
        'asset_account_code': '1501', 'depreciation_account_code': '1591',
        'depreciation_expense_account_code': '5600', 'posting_mode': 'OPEN',
    }, None, path)


def test_fixed_asset_sale_posts_gain_and_deactivates_asset(tmp_path):
    path = tmp_path / 'sale.sqlite'
    asset = _asset(path)
    result = db.dispose_fixed_asset(asset['asset_id'], '2026-12-01', 1200, '101', 'بيع القارب', None, path)
    assert result['carrying_amount'] == 1000
    assert result['gain'] == 200
    assert result['loss'] == 0
    with sqlite3.connect(path) as con:
        active = con.execute('SELECT is_active FROM fixed_assets WHERE asset_id=?', (asset['asset_id'],)).fetchone()[0]
        lines = con.execute('SELECT ROUND(SUM(debit),2),ROUND(SUM(credit),2) FROM journal_lines WHERE journal_id=?', (result['journal_id'],)).fetchone()
        kinds = {r[0] for r in con.execute('SELECT account_code FROM journal_lines WHERE journal_id=?', (result['journal_id'],))}
    assert active == 0
    assert lines == (1200.0, 1200.0)
    assert {'101', '1501', '6206'} <= kinds


def test_fixed_asset_disposal_without_proceeds_posts_loss(tmp_path):
    path = tmp_path / 'scrap.sqlite'
    asset = _asset(path)
    result = db.dispose_fixed_asset(asset['asset_id'], '2026-12-01', 0, None, 'تالف وغير صالح للاستخدام', None, path)
    assert result['loss'] == 1000
    assert result['gain'] == 0
    with sqlite3.connect(path) as con:
        lines = con.execute('SELECT ROUND(SUM(debit),2),ROUND(SUM(credit),2) FROM journal_lines WHERE journal_id=?', (result['journal_id'],)).fetchone()
    assert lines == (1000.0, 1000.0)


def test_fixed_asset_cannot_be_disposed_twice(tmp_path):
    path = tmp_path / 'duplicate.sqlite'
    asset = _asset(path)
    db.dispose_fixed_asset(asset['asset_id'], '2026-12-01', 0, None, 'تالف', None, path)
    with pytest.raises(ValueError, match='غير موجود أو سبق استبعاده'):
        db.dispose_fixed_asset(asset['asset_id'], '2026-12-02', 0, None, 'تالف', None, path)


def test_fixed_asset_disposal_respects_closed_period(tmp_path):
    path = tmp_path / 'closed.sqlite'
    asset = _asset(path)
    with sqlite3.connect(path) as con:
        con.execute("INSERT INTO accounting_periods(date_from,date_to,status) VALUES('2026-12-01','2026-12-31','CLOSED')")
    with pytest.raises(ValueError, match='فترة محاسبية مغلقة'):
        db.dispose_fixed_asset(asset['asset_id'], '2026-12-15', 0, None, 'تالف', None, path)
