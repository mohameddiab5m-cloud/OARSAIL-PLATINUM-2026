import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def _load_database():
    spec = importlib.util.spec_from_file_location("oarsail_stage379_database", ROOT / "src" / "database.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def test_historical_rowing_session_price_is_not_compared_to_subscription():
    db = _load_database()
    assert db._validate_rowing_session_unit_price(None, 700, 1) == 700.00
    assert db._validate_rowing_session_unit_price(None, 1400, 2) == 700.00

def test_historical_price_validation_keeps_basic_numeric_safeguards():
    db = _load_database()
    try:
        db._validate_rowing_session_unit_price(None, 700, 0)
    except ValueError:
        pass
    else:
        raise AssertionError("zero quantity must remain invalid")
    try:
        db._validate_rowing_session_unit_price(None, -10, 1)
    except ValueError:
        pass
    else:
        raise AssertionError("negative gross amount must remain invalid")

def test_brand_palette_and_common_report_headers_are_present():
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    assert '"navy":"#003E68"' in app
    assert '"blue":"#279ACF"' in app
    assert '"bg":"#9DD8F2"' in app
    assert "شعار الأكاديمية" in app
    assert "تاريخ التقرير:" in app
    assert "free_name_field" in app
