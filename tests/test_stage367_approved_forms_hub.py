from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")


def test_approved_forms_hub_is_registered_and_reachable():
    assert "def approved_forms_hub(self, parent):" in APP
    assert 'elif kind == "approved_forms":' in APP
    assert '("النماذج المعتمدة","▦",lambda:self.open_workspace_page("النماذج المعتمدة","approved_forms"))' in APP


def test_hub_routes_to_existing_approved_workflows():
    expected = [
        "self.open_direct_activity_registration(\"KAYAKING\")",
        "self.open_direct_activity_registration(\"ROWING\")",
        "self.show_kayak_captain_rates",
        "self.add_captain_payment",
        "self.open_kayak_owner_settlement_form",
        "self.manage_expense_taxonomy",
        "self.add_expense",
        "self.manage_suppliers",
        "self.open_workspace_page(\"الأصناف والمخزون\",\"equipment\")",
        "self.open_workspace_page(\"الأصول الثابتة\",\"assets\")",
    ]
    for route in expected:
        assert route in APP
