from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
def test_platform_controls_are_outside_payment_table():
    block=APP[APP.index("payment_headers="):APP.index("def payment_selected",APP.index("payment_headers="))]
    assert 'platform_box.grid(row=8' in block
    assert 'tk.Label(method_box,text="جهة التحصيل' not in block
    assert 'platform_row=tk.Frame(platform_box' in block
def test_dashboard_has_party_supplier_actions():
    assert '("المدينون والدائنون والموردون"' in APP
    assert '"party_new":self.manage_party_account' in APP
    assert '"party_transaction":self.record_party_transaction_ui' in APP
    assert '"party_statement":self.show_party_account_statement' in APP
def test_party_form_creates_named_independent_account():
    assert 'def manage_party_account(self):' in APP
    assert 'db.create_party_account(data,self.user["user_id"])' in APP
