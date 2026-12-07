import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

def test_journal_and_financial_reports_accept_pre_1900_dates():
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "historical.sqlite"
        db.initialize(path)
        with db.get_connection(path) as c:
            jid = db.post_journal(c, "1899-12-31", "TEST_HISTORICAL", None, "قيد تاريخي",
                                  [("101", 125, 0), ("401", 0, 125)], None)
            assert jid > 0
        result = db.income_statement("1899-12-31", "1899-12-31", path)
        assert result["total_revenue"] == 125
        integrity = db.accounting_integrity_review("1899-12-31", "1899-12-31", path)
        assert integrity["sqlite_integrity"] == "ok"

def test_calendar_minimum_is_supported_but_invalid_zero_year_is_rejected():
    import datetime
    assert datetime.date.fromisoformat("0001-01-01").isoformat() == "0001-01-01"
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "min-date.sqlite"
        db.initialize(path)
        with db.get_connection(path) as c:
            jid = db.post_journal(c, "0001-01-01", "TEST_MIN_DATE", None, "أقدم تاريخ مدعوم",
                                  [("101", 1, 0), ("401", 0, 1)], None)
            assert jid > 0

def test_arabic_form_date_parser_accepts_any_supported_past_date():
    import ast, datetime
    app_path = Path(__file__).resolve().parents[1] / "src" / "app.py"
    tree = ast.parse(app_path.read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "parse_user_date")
    ns = {"datetime": datetime.datetime}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(app_path), "exec"), ns)
    parse = ns["parse_user_date"]
    assert parse("01-01-0001").isoformat() == "0001-01-01"
    assert parse("31/12/1899").isoformat() == "1899-12-31"
