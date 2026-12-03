from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "src" / "app.py"


def test_refund_has_dedicated_home_entry_and_is_available_to_finance_or_expenses():
    source = APP.read_text(encoding="utf-8")
    assert '("مردودات الإيرادات","journals","refunds")' in source
    assert 'if kind == "refunds":' in source
    assert 'security.allowed(con,self.user["user_id"],"expenses","view")' in source
    assert '("مردودات الإيرادات المسجلة",lambda:self.open_workspace_page("مردودات الإيرادات","refunds"))' in source


def test_refund_action_is_available_from_revenue_workspace():
    source = APP.read_text(encoding="utf-8")
    assert 'acts=[("إضافة إيراد",self.add_revenue),("تسجيل مردود إيرادات",self.add_refund)' in source


def test_transfers_are_explicitly_named_in_home_accounting_menu():
    source = APP.read_text(encoding="utf-8")
    assert '("نموذج التحويلات بين الحسابات","journals","transfers")' in source
    assert 'elif kind=="transfers":' in source
    assert 'acts=[("تحويل جديد",self.add_transfer)' in source
