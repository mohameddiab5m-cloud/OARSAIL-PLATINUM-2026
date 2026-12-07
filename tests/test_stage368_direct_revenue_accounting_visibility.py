from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")


def test_direct_revenue_form_displays_posting_account():
    assert 'حساب الإيراد:' in APP
    assert 'SELECT account_name FROM accounts WHERE account_code=?' in APP


def test_direct_revenue_register_displays_waffarha_commission_and_receivable():
    assert 'waffarha_commission_amount' in APP
    assert 'waffarha_receivable_amount' in APP
    assert 'عمولة 10%' in APP
    assert 'مستحق وفرها 90%' in APP


def test_stage_version_is_aligned():
    assert (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip() == "71.9.181"
    assert 'APP_STAGE = 406' in APP
    installer = (ROOT / "installer" / "OarSailPro.iss").read_text(encoding="utf-8-sig")
    assert '#define MyAppVersion "71.9.181"' in installer
    build = (ROOT / "build_windows.bat").read_text(encoding="utf-8-sig")
    assert 'Stage 406' in build
