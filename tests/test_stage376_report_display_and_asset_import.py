import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
from app import report_display_text


def test_report_display_hides_account_codes_but_keeps_account_names():
    assert report_display_text("404 — إيرادات الاشتراكات: 2,500.00 ج.م") == "إيرادات الاشتراكات: 2,500.00 ج.م"
    assert report_display_text("حساب التحصيل 101: 300.00 ج.م") == "حساب التحصيل الصندوق النقدي: 300.00 ج.م"
    assert report_display_text("5102 — أجور كباتن التجديف الشهرية: 9,560.00") == "أجور كباتن التجديف الشهرية: 9,560.00"
    assert report_display_text("13000033 — حساب عميل - مونيكا") == "حساب عميل - مونيكا"


def test_report_print_preview_and_exports_apply_code_masking():
    app=(ROOT/"src/app.py").read_text(encoding="utf-8")
    assert "report_display_text(tree.heading(k,\"text\"))" in app
    assert "report_display_text(list(raw_values.get(item,tree.item(item,\"values\")))[i])" in app
    assert "item=report_display_text(line).strip()" in app
    assert "الإجمالي الختامي للتقرير:" in app


def test_asset_review_seed_has_separate_acquisition_lines_and_explicit_quantities(tmp_path):
    seed=json.loads((ROOT/"data/asset_inventory_stage401.json").read_text(encoding="utf-8"))
    review=json.loads((ROOT/"data/asset_inventory_nonasset_review_stage401.json").read_text(encoding="utf-8"))
    assert len(seed)==60
    assert len(review)==44
    device_purchase=[x for x in seed if x["source_row"]==7]
    assert {x["asset_name"]:x["quantity"] for x in device_purchase}=={"لاب توب hb":1,"برنتر hb ink tank 515":1}
    assert all(x["acquisition_date"]=="2022-08-01" for x in device_purchase)


def test_review_import_does_not_post_acquisition_journals_and_keeps_verified_quantity(tmp_path):
    path=tmp_path/"assets_review.sqlite"
    db.initialize(path)
    with db.get_connection(path) as c:
        rows=c.execute("""SELECT asset_name,quantity,acquisition_cost,acquisition_journal_id
            FROM fixed_assets WHERE asset_code LIKE 'OAR-IMPORT-%'""").fetchall()
        review_count=c.execute("SELECT COUNT(*) FROM asset_import_review").fetchone()[0]
    assert len(rows)==60
    assert all(r["acquisition_journal_id"] is None for r in rows)
    assert any(r["asset_name"]=="لاب توب hb" and r["quantity"]==1 and r["acquisition_cost"]==8600 for r in rows)
    assert review_count==44


def test_fixed_asset_entry_has_item_name_quantity_cost_and_acquisition_date():
    app=(ROOT/"src/app.py").read_text(encoding="utf-8")
    for label in ('"اسم الأصل"','"الكمية"','"تاريخ الورود / الاقتناء"','"تكلفة الاقتناء الرأسمالية"'):
        assert label in app
    assert "stage376_asset_inventory_quantity_review" in (ROOT/"src/database.py").read_text(encoding="utf-8")


def test_release_identity_is_unified():
    assert (ROOT/"VERSION.txt").read_text(encoding="utf-8").strip()=="71.9.181"
    app=(ROOT/"src/app.py").read_text(encoding="utf-8")
    installer=(ROOT/"installer/OarSailPro.iss").read_text(encoding="utf-8")
    assert 'return "71.9.181"' in app
    assert "APP_STAGE = 406" in app
    assert '#define MyAppVersion "71.9.181"' in installer
    assert "AppVersion=71.9.181" in installer


def test_unverified_inventory_is_separate_from_financial_asset_totals(tmp_path):
    path=tmp_path/"review_separation.sqlite"
    db.initialize(path)
    report=db.fixed_asset_statistics("2026-12-04",path)
    assert report["asset_count"]==0
    assert report["review_asset_count"]==60
    assert report["review_asset_cost"]>0
    assert len(report["assets"])==0
    assert len(report["review_assets"])==60
    depreciation=db.fixed_asset_depreciation_report("2026-11-01","2026-11-30",path)
    assert depreciation["rows"]==[]
    assert depreciation["total_period_depreciation"]==0
