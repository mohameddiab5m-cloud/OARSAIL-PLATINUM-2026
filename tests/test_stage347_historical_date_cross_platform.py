import ast
import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def _helpers():
    tree = ast.parse((ROOT / "src" / "app.py").read_text(encoding="utf-8"))
    names = {"parse_user_date", "format_date_dmy", "display_user_date"}
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    ns = {"date": datetime.date, "datetime": datetime.datetime, "re": __import__("re")}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(ROOT / "src" / "app.py"), "exec"), ns)
    return ns

def test_historical_dates_parse_in_all_supported_formats():
    h = _helpers(); parse = h["parse_user_date"]
    assert parse("31-12-1899").isoformat() == "1899-12-31"
    assert parse("31/12/1899").isoformat() == "1899-12-31"
    assert parse("1899-12-31").isoformat() == "1899-12-31"
    assert parse("1/1/0001").isoformat() == "0001-01-01"

def test_historical_date_display_is_zero_padded_and_platform_independent():
    h = _helpers(); display = h["display_user_date"]
    assert display("0001-01-02") == "02-01-0001"
    assert display("1899-12-31") == "31-12-1899"
    assert display("0099-03-04") == "04-03-0099"

def test_invalid_and_impossible_dates_are_rejected():
    parse = _helpers()["parse_user_date"]
    for raw in ("0000-01-01", "31-02-1899", "2026-13-01", "not-a-date", "10000-01-01"):
        try: parse(raw)
        except ValueError: pass
        else: raise AssertionError(f"Invalid date accepted: {raw}")

def test_release_identity_is_current_release_identity():
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    build = (ROOT / "build_windows.bat").read_text(encoding="utf-8-sig")
    iss = (ROOT / "installer" / "OarSailPro.iss").read_text(encoding="utf-8-sig")
    assert (ROOT / "VERSION.txt").read_text().strip() == "71.9.151"
    assert "APP_STAGE = 369" in app
    assert "Stage 369" in build and "APP_STAGE = 369" in build
    assert '#define MyAppVersion "71.9.151"' in iss and 'AppVersion=71.9.151' in iss
