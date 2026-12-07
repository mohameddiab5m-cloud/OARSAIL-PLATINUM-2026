import ast
import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def helpers():
    tree = ast.parse((ROOT / "src" / "app.py").read_text(encoding="utf-8"))
    wanted = {"parse_user_date", "format_date_dmy", "format_datetime_display", "display_user_date"}
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in wanted]
    ns = {"date": datetime.date, "datetime": datetime.datetime}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(ROOT / "src" / "app.py"), "exec"), ns)
    return ns

def test_historical_dates_display_consistently_without_strftime():
    h = helpers()
    assert h["format_date_dmy"](datetime.date(1, 1, 2)) == "02-01-0001"
    assert h["format_date_dmy"](datetime.date(99, 3, 4)) == "04-03-0099"
    assert h["format_datetime_display"]("0001-01-02T03:04:00") == "02-01-0001 03:04"
    assert h["display_user_date"]("1899-12-31") == "31-12-1899"

def test_release_identity_stage348():
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    iss = (ROOT / "installer" / "OarSailPro.iss").read_text(encoding="utf-8")
    assert (ROOT / "VERSION.txt").read_text().strip() == "71.9.181"
    assert "APP_STAGE = 406" in app
    assert '#define MyAppVersion "71.9.181"' in iss
    assert 'AppVersion=71.9.181' in iss
