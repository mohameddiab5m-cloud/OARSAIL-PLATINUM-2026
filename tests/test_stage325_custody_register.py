import sqlite3
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def test_custody_item_is_recorded_without_gl_posting(tmp_path):
    path = tmp_path / 'custody.sqlite'
    db.initialize(path)
    item_id = db.register_custody_item({
        'item_name': 'قارب تابع لبوردز', 'owner_name': 'Boards & Boats',
        'category': 'قوارب', 'quantity': 2, 'received_date': '2026-01-10',
        'location': 'النادي', 'condition': 'سليم', 'document_ref': 'محضر 10',
    }, None, path)
    items = db.list_custody_items(path)
    assert len(items) == 1 and items[0]['custody_id'] == item_id
    with sqlite3.connect(path) as con:
        assert con.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type LIKE '%CUSTODY%'").fetchone()[0] == 0
        assert con.execute("SELECT COUNT(*) FROM fixed_assets WHERE asset_name='قارب تابع لبوردز'").fetchone()[0] == 0


def test_custody_return_is_audited_and_not_repeatable(tmp_path):
    path = tmp_path / 'custody_return.sqlite'
    db.initialize(path)
    item_id = db.register_custody_item({'item_name':'معدة أمانة','owner_name':'الجامعة','quantity':1,'received_date':'2026-01-01'}, None, path)
    assert db.return_custody_item(item_id, '2026-02-01', None, path)
    assert db.list_custody_items(path)[0]['status'] == 'RETURNED'
    try:
        db.return_custody_item(item_id, '2026-02-02', None, path)
    except ValueError:
        pass
    else:
        raise AssertionError('returned custody item cannot be returned twice')
