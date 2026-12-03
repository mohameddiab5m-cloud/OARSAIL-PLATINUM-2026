from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")

def test_third_party_boat_rental_has_expense_create_route():
    block = APP.split("def can_write(self):", 1)[1].split("def home_tab(self,parent):", 1)[0]
    assert '\"add_boat_rental_expense\":\"expenses\"' in block
    assert 'def add_boat_rental_expense(self):' in APP

def test_refund_accepts_finance_or_expense_entry_permission():
    block = APP.split("def add_refund(self):", 1)[1].split("def add_asset(self):", 1)[0]
    assert 'self.authorize("journals", "create", show_message=False)' in block
    assert 'self.authorize("expenses", "create", show_message=False)' in block
    assert 'تسجيل مردود الإيرادات يتطلب صلاحية' in block
    assert 'db.add_refund(' in block

def test_expense_role_has_expense_create_not_journal_create():
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    import security_adapter
    assert "create" in security_adapter.RULES["EXPENSES"]["expenses"]
    assert "create" not in security_adapter.RULES["EXPENSES"].get("journals", set())
