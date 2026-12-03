from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]

def test_staff_register_schema_and_functions_exist():
    source = (ROOT / "src" / "database.py").read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS staff_members" in source
    assert "def add_staff_member(" in source
    assert "def list_staff_members(" in source

def test_staff_center_is_available_from_main_navigation():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    assert '("العاملون والعمالة","♙",self.show_staff_center)' in source
    assert "def show_staff_center(self):" in source
    assert "كشف العاملين والعمالة" in source
    ast.parse(source)
