from datetime import date
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "app.py"


def _parse_user_date_function():
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "parse_user_date")
    module = ast.Module(body=[node], type_ignores=[])
    ns = {"datetime": __import__("datetime").datetime}
    exec(compile(module, str(APP), "exec"), ns)
    return ns["parse_user_date"]


def test_historical_dates_are_accepted():
    parse = _parse_user_date_function()
    assert parse("01-01-2020").isoformat() == "2020-01-01"
    assert parse("2024-06-15").isoformat() == "2024-06-15"


def test_revenue_date_is_canonical_water_entry_date_and_customer_is_editable():
    src = APP.read_text(encoding="utf-8")
    # Stage381 uses one date field for Kayak operation/revenue entry;
    # the old separate water_date control was intentionally consolidated.
    assert '"KAYAKING": ("تاريخ العملية"' in src
    assert 'add_field(date_label, "date", 0, 2, width=16)' in src
    assert 'revenue_date = parse_user_date(vars_["date"].get(), "تاريخ الإيراد").isoformat()' in src
    assert 'operation_date = revenue_date' in src
    assert 'customer_input.configure(state="normal")' in src
    assert 'or vars_["customer"].get().strip()' in src


def test_main_report_shows_requested_period():
    src = APP.read_text(encoding="utf-8")
    assert 'الفترة المطلوبة: من {display_user_date(d1)} إلى {display_user_date(d2)}' in src
    assert 'period_caption.set(f"الفترة المطلوبة: من {display_user_date(date_from_text)} إلى {display_user_date(date_to_text)}")' in src
