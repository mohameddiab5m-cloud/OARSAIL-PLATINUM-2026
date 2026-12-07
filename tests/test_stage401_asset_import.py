import json
import sqlite3
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def test_stage401_imports_sixty_asset_candidates_and_44_separate_review_lines(tmp_path):
    assets=json.loads((ROOT/"data/asset_inventory_stage401.json").read_text(encoding="utf-8"))
    review=json.loads((ROOT/"data/asset_inventory_nonasset_review_stage401.json").read_text(encoding="utf-8"))
    assert len(assets)==60
    assert len(review)==44
    path=tmp_path/"stage401.sqlite"
    db.initialize(path)
    db.initialize(path)
    with db.get_connection(path) as c:
        imported=c.execute("SELECT * FROM fixed_assets WHERE import_source_key IS NOT NULL").fetchall()
        review_rows=c.execute("SELECT * FROM asset_import_review").fetchall()
        posted=c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type IN ('FIXED_ASSET_ACQUISITION','FIXED_ASSET_OPENING')").fetchone()[0]
    assert len(imported)==60
    assert len(review_rows)==44
    assert posted==0
    assert all(r["asset_account_code"] is None and r["acquisition_journal_id"] is None for r in imported)


def test_stage401_keeps_source_amounts_and_does_not_invent_ownership_or_quantity():
    assets=json.loads((ROOT/"data/asset_inventory_stage401.json").read_text(encoding="utf-8"))
    review=json.loads((ROOT/"data/asset_inventory_nonasset_review_stage401.json").read_text(encoding="utf-8"))
    assert round(sum(x["acquisition_cost"] or 0 for x in assets+review),2)==1043733.57
    assert all(x["ownership_status"] in {"غير محدد بالمصدر","معلق لحين اعتماد مجلس الإدارة"} for x in assets+review)
    assert any(x["quantity"] is None for x in assets+review)
    assert all(x["source_key"] for x in assets+review)
