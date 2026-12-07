import sqlite3
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def test_historical_asset_posts_to_opening_equity_without_cash_or_depreciation(tmp_path):
    path = tmp_path / 'fixed_asset_opening.sqlite'
    db.initialize(path)
    result = db.register_fixed_asset({
        'asset_name': 'قارب اختبار تاريخي', 'category': 'قوارب', 'quantity': 1,
        'acquisition_date': '2022-08-01', 'acquisition_cost': 125000,
        'residual_value': 0, 'useful_life_months': 0,
        'asset_account_code': '1501', 'depreciation_account_code': '1591',
        'depreciation_expense_account_code': '5600', 'posting_mode': 'OPEN',
        'depreciation_start_date': '', 'notes': 'اختبار رصيد افتتاحي'
    }, None, path)
    assert result['opening_balance'] is True
    con = sqlite3.connect(path)
    lines = con.execute('SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=? ORDER BY account_code', (result['journal_id'],)).fetchall()
    assert lines == [('1501', 125000.0, 0.0), ('3090', 0.0, 125000.0)]
    asset = con.execute('SELECT acquisition_journal_id,useful_life_months,depreciation_start_date FROM fixed_assets WHERE asset_id=?', (result['asset_id'],)).fetchone()
    assert asset == (result['journal_id'], 0, '')
    assert con.execute("SELECT COUNT(*) FROM journal_lines WHERE journal_id=? AND account_code IN ('101','102','103','104')", (result['journal_id'],)).fetchone()[0] == 0
    con.close()


def test_historical_asset_opening_cannot_link_same_journal_twice(tmp_path):
    path = tmp_path / 'fixed_asset_opening_duplicate.sqlite'
    db.initialize(path)
    data = {'asset_name':'قارب مكرر','quantity':1,'acquisition_date':'2022-08-01','acquisition_cost':1000,
            'asset_account_code':'1501','posting_mode':'OPEN'}
    first = db.register_fixed_asset(data, None, path)
    with db.get_connection(path) as con:
        assert con.execute('SELECT COUNT(*) FROM fixed_assets WHERE acquisition_journal_id=?',(first['journal_id'],)).fetchone()[0] == 1
