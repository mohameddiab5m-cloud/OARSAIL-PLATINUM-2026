from pathlib import Path
import ast

APP = Path(__file__).resolve().parents[1] / "src" / "app.py"


def test_stage52_calculator_is_available_from_main_navigation():
    source = APP.read_text(encoding="utf-8")
    assert '("الآلة الحاسبة",self.open_calculator)' in source
    assert "def open_calculator(self):" in source


def test_stage52_calculator_uses_safe_expression_parser():
    source = APP.read_text(encoding="utf-8")
    assert "ast.parse(expression.get().strip(),mode=\"eval\")" in source
    assert "eval(" not in source


def test_stage52_calculator_does_not_write_accounting_records():
    source = APP.read_text(encoding="utf-8")
    start = source.index("    def open_calculator(self):")
    end = source.index("    def dashboard(self):", start)
    calculator = source[start:end]
    for forbidden in ("db.add_revenue", "db.add_expense", "db.add_journal", "INSERT INTO"):
        assert forbidden not in calculator
