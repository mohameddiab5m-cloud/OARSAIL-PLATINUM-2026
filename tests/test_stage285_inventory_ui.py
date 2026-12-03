from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")


def test_main_navigation_exposes_inventory_workspace():
    assert '"المخزون والمستهلكات"' in APP
    assert 'elif kind=="equipment":' in APP


def test_inventory_workspace_has_direct_item_receipt_issue_opening_and_register_actions():
    block = APP[APP.index('        elif kind=="equipment":'):APP.index('        elif kind=="attendance":')]
    for label in (
        '"إضافة صنف جديد"',
        '"إضافة كمية للمخزون"',
        '"صرف من المخزون"',
        '"تسجيل رصيد افتتاحي"',
        '"سجل حركات المخزون"',
        '"تقرير المخزون والتقييم"',
    ):
        assert label in block


def test_item_and_movement_forms_call_journalled_database_functions():
    assert "db.add_inventory_item(" in APP
    assert "db.post_inventory_opening_balance(" in APP
    assert '"movement_type":"IN"' in APP
    assert '"movement_type":"OUT"' in APP
    assert "db.add_inventory_movement(" in APP


def test_equipment_generic_edit_form_does_not_expose_quantity_field():
    line = next(line for line in APP.splitlines() if '"equipment_inventory": ("settings", "equipment_id"' in line)
    assert '"quantity"' not in line
    assert '"minimum_quantity"' in line
