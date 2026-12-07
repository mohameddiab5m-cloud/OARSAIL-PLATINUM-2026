import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def _asset(path, code, name, category, cost, market):
    return db.register_fixed_asset({
        'asset_code': code, 'asset_name': name, 'category': category, 'quantity': 2,
        'acquisition_date': '2020-01-15', 'acquisition_cost': cost,
        'market_value': market, 'valuation_date': '2026-11-30',
        'asset_account_code': '1501', 'depreciation_account_code': '1591',
        'depreciation_expense_account_code': '5600', 'posting_mode': 'OPEN',
        'useful_life_months': 120,
    }, None, path)


def test_asset_statistics_separates_owned_assets_equipment_and_custody(tmp_path):
    path = tmp_path / 'asset_statistics.sqlite'
    db.initialize(path)
    with db.get_connection(path) as c:
        c.execute('DELETE FROM fixed_asset_valuations')
        c.execute('DELETE FROM fixed_asset_disposals')
        c.execute('DELETE FROM fixed_asset_maintenance')
        c.execute('DELETE FROM fixed_assets')
    first = _asset(path, 'STAT-1', 'قارب تجديف', 'قوارب', 50000, 54000)
    second = _asset(path, 'STAT-2', 'جهاز تدريب', 'أجهزة', 12000, 10000)
    with db.get_connection(path) as c:
        c.execute("INSERT INTO equipment_inventory(equipment_name,quantity,unit,condition_status) VALUES(?,?,?,?)", ('مجاديف', 8, 'قطعة', 'GOOD'))
        c.execute("INSERT INTO custody_items(item_name,owner_name,category,quantity,received_date,status) VALUES(?,?,?,?,?,?)", ('معدات مستعارة', 'جهة خارجية', 'معدات', 3, '2025-01-01', 'IN_CUSTODY'))
    report = db.fixed_asset_statistics('2026-11-30', path)
    assert report['asset_count'] == 2
    assert report['asset_quantity'] == 4
    assert report['acquisition_cost'] == 62000
    assert report['market_value'] == 64000
    assert report['equipment_item_types'] == 1
    assert report['equipment_quantity'] == 8
    assert report['custody_item_types'] == 1
    assert report['custody_quantity'] == 3
    assert {r['category'] for r in report['categories']} == {'قوارب', 'أجهزة'}
    assert {r['asset_id'] for r in report['assets']} == {first['asset_id'], second['asset_id']}


def test_asset_statistics_does_not_add_unowned_equipment_to_asset_cost(tmp_path):
    path = tmp_path / 'asset_statistics_separation.sqlite'
    db.initialize(path)
    with db.get_connection(path) as c:
        c.execute('DELETE FROM fixed_asset_valuations')
        c.execute('DELETE FROM fixed_asset_disposals')
        c.execute('DELETE FROM fixed_asset_maintenance')
        c.execute('DELETE FROM fixed_assets')
        c.execute("INSERT INTO equipment_inventory(equipment_name,quantity,unit) VALUES('سترات نجاة',12,'قطعة')")
    report = db.fixed_asset_statistics('2026-11-30', path)
    assert report['asset_count'] == 0
    assert report['acquisition_cost'] == 0
    assert report['market_value'] == 0
    assert report['equipment_quantity'] == 12


def test_asset_statistics_exposes_historical_unit_purchase_price_and_current_condition(tmp_path):
    path = tmp_path / 'asset_unit_cost.sqlite'
    db.initialize(path)
    with db.get_connection(path) as c:
        c.execute('DELETE FROM fixed_asset_valuations')
        c.execute('DELETE FROM fixed_asset_disposals')
        c.execute('DELETE FROM fixed_asset_maintenance')
        c.execute('DELETE FROM fixed_assets')
    created = db.register_fixed_asset({
        'asset_code': 'UNIT-PRICE-1', 'asset_name': 'قارب كاياك', 'category': 'قوارب',
        'quantity': 4, 'acquisition_date': '2024-05-10', 'acquisition_cost': 80000,
        'market_value': 70000, 'valuation_date': '2026-12-01',
        'condition_status': 'يحتاج صيانة', 'asset_account_code': '1501',
        'depreciation_account_code': '1591', 'depreciation_expense_account_code': '5600',
        'posting_mode': 'OPEN', 'useful_life_months': 120,
    }, None, path)
    report = db.fixed_asset_statistics('2026-12-03', path)
    asset = next(a for a in report['assets'] if a['asset_id'] == created['asset_id'])
    assert asset['acquisition_date'] == '2024-05-10'
    assert asset['quantity'] == 4
    assert asset['acquisition_cost'] == 80000
    assert asset['unit_acquisition_cost'] == 20000
    assert asset['current_condition'] == 'يحتاج صيانة'
