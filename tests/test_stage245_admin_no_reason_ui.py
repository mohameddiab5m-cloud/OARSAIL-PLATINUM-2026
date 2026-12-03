from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "src" / "app.py"
DB = Path(__file__).resolve().parents[1] / "src" / "database.py"

def test_master_record_edit_does_not_request_reason():
    source = APP.read_text(encoding="utf-8")
    block = source[source.index("    def edit_selected_master_record("):source.index("    def toggle_selected_master_record(")]
    assert 'سبب التعديل' not in block
    assert 'MASTER_EDIT_REASON' not in block

def test_subscription_correction_ui_does_not_request_reason():
    source = APP.read_text(encoding="utf-8")
    block = source[source.index("    def correct_selected_subscription_sale("):source.index("    def edit_selected_record_date(")]
    assert 'سبب التصحيح (إلزامي)' not in block
    assert 'v["reason"]' not in block

def test_financial_correction_helpers_accept_blank_reason():
    source = DB.read_text(encoding="utf-8")
    captain = source[source.index("def correct_captain_payment("):source.index("def captain_payment_correction_history(")]
    subscription = source[source.index("def correct_subscription_sale("):source.index("def subscription_sale_correction_history(")]
    assert "or 'تعديل إداري دون طلب سبب من المستخدم.'" in captain
    assert "or 'تعديل إداري دون طلب سبب من المستخدم.'" in subscription
