from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "app.py"
DB = ROOT / "src" / "database.py"


def test_asset_workspace_exposes_dedicated_acquisition_register():
    source = APP.read_text(encoding="utf-8")
    assert '"كشف أصناف الأصول والمعدات: الاسم والعدد وتاريخ الاقتناء والسعر",self.show_asset_equipment_acquisition_register' in source
    assert "def show_asset_equipment_acquisition_register(self):" in source


def test_register_shows_requested_fields_for_assets_and_equipment():
    source = APP.read_text(encoding="utf-8")
    method = source.split("def show_asset_equipment_acquisition_register(self):", 1)[1].split("def show_fixed_asset_statistics(self):", 1)[0]
    for field in ("اسم الصنف / الأصل", "العدد", "تاريخ الاقتناء", "سعر الوحدة وقت الشراء", "إجمالي التكلفة"):
        assert field in method
    assert "opening_date" in method and "opening_unit_cost" in method
    assert "first_in_date" in method and "first_in_cost" in method


def test_unrecorded_historical_cost_is_not_invented():
    source = APP.read_text(encoding="utf-8")
    method = source.split("def show_asset_equipment_acquisition_register(self):", 1)[1].split("def show_fixed_asset_statistics(self):", 1)[0]
    assert '"غير مسجل"' in method
    assert "لا يتم تقديرها تخمينياً" in method


def test_inventory_migration_contains_opening_acquisition_fields():
    source = DB.read_text(encoding="utf-8")
    assert '"opening_unit_cost":"REAL NOT NULL DEFAULT 0"' in source
    assert '"opening_date":"TEXT"' in source
