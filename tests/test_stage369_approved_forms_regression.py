from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/'src'/'app.py').read_text(encoding='utf-8')

def test_approved_forms_have_native_application_routes():
    for token in ('def approved_forms_hub(', 'def open_direct_activity_registration(', 'def add_expense(', 'def add_captain_payment(', 'def open_kayak_owner_settlement_form('):
        assert token in APP
    for token in ('"direct_kayak"', '"direct_rowing"', '"owner_settlement"', '"expense_taxonomy"', '"pay_captain"'):
        assert token in APP

def test_revenue_workspace_protects_required_fields_from_saved_designer_styles():
    assert 'protect_revenue_layout = (getattr(self, "current_workspace_kind", None) == "revenues")' in APP
    assert 'if protect_revenue_layout:' in APP

def test_stage369_release_identity_is_aligned():
    version=(ROOT/'VERSION.txt').read_text(encoding='utf-8').strip()
    installer=(ROOT/'installer'/'OarSailPro.iss').read_text(encoding='utf-8')
    build=(ROOT/'build_windows.bat').read_text(encoding='utf-8-sig')
    assert version=='71.9.181'
    assert 'APP_STAGE = 406' in APP
    assert f'#define MyAppVersion "{version}"' in installer
    assert 'Stage 406' in build
