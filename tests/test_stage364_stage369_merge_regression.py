from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')

def test_revenue_workspace_protects_all_activity_forms_from_saved_designer_layout():
    assert 'protect_revenue_layout = (getattr(self, "current_workspace_kind", None) == "revenues")' in APP

def test_direct_revenue_customer_query_matches_current_schema():
    assert 'SELECT customer_id, customer_name, phone FROM customers' in APP
    assert 'r.group_name' in APP
    assert 'r.entity_name' not in APP

def test_approved_forms_hub_is_reachable_and_contains_core_forms():
    assert 'def approved_forms_hub(' in APP
    assert 'elif kind == "approved_forms":' in APP
    for token in ('"direct_kayak"', '"direct_rowing"', '"owner_settlement"', '"expense_taxonomy"', '"pay_captain"'):
        assert token in APP

def test_revenue_register_shows_waffarha_commission_and_receivable():
    assert 'waffarha_commission_amount' in APP
    assert 'waffarha_receivable_amount' in APP
