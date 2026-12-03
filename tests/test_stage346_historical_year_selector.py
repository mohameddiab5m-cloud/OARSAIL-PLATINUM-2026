import ast
import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_helper(name):
    tree = ast.parse((ROOT / "src" / "app.py").read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    ns = {"date": datetime.date, "calendar": __import__("calendar")}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(ROOT / "src" / "app.py"), "exec"), ns)
    return ns[name]


def test_month_bounds_accept_earliest_year():
    bounds = _load_helper("month_period_bounds")
    assert bounds(1, 1) == (datetime.date(1, 1, 1), datetime.date(1, 1, 31))


def test_month_bounds_accept_pre_1900_leap_february():
    bounds = _load_helper("month_period_bounds")
    assert bounds(1896, 2) == (datetime.date(1896, 2, 1), datetime.date(1896, 2, 29))


def test_month_bounds_accept_maximum_year_without_overflow():
    bounds = _load_helper("month_period_bounds")
    assert bounds(9999, 12) == (datetime.date(9999, 12, 1), datetime.date(9999, 12, 31))


def test_month_bounds_rejects_out_of_range_year_and_month():
    bounds = _load_helper("month_period_bounds")
    for year, month in ((0, 1), (10000, 1), (2026, 0), (2026, 13)):
        try:
            bounds(year, month)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Expected invalid period rejection: {year}-{month}")


def test_dashboard_year_selector_is_editable_and_has_no_2020_floor():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    assert "state=\"normal\",width=8,justify=\"center\"" in source
    assert "range(max(1,today.year-10)" in source
    assert "month_period_bounds(year,month)" in source
