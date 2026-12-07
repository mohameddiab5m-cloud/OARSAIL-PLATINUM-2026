from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")

def test_third_party_boat_rental_has_expense_create_route():
    block = APP.split("def can_write(self):", 1)[1].split("def home_tab(self,parent):", 1)[0]
    assert '\"add_boat_rental_expense\":\"expenses\"' in block
    # The entry handler intentionally supports both direct register launches
    # and a modal child dialog with a refresh callback. Keep the full current
    # signature here; requiring the former zero-argument signature rejects the
    # Stage391 modal workflow even though the route is implemented.
    assert 'def add_boat_rental_expense(self, parent=None, on_saved=None):' in APP
    handler = APP.split('def add_boat_rental_expense(self, parent=None, on_saved=None):', 1)[1].split(
        'def show_boat_rental_expense_register(self, open_new=False):', 1
    )[0]
    assert 'if parent is None and on_saved is None:' in handler
    assert 'return self.show_boat_rental_expense_register(open_new=True)' in handler
    assert 'if callable(on_saved): on_saved()' in handler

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
