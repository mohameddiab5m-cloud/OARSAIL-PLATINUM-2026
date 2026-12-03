from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def test_legacy_wage_reconciliation_is_reachable_from_main_dashboard():
    app=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
    assert "مطابقة قيود أجور الكباتن القديمة 205/206" in app
    assert '"legacy_wage_reconciliation":self.show_legacy_wage_reconciliation' in app
    assert "def show_legacy_wage_reconciliation(self):" in app

def test_reconciliation_ui_is_read_only_and_exportable():
    app=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
    start=app.index("    def show_legacy_wage_reconciliation(self):")
    end=app.index("    def show_supplier_expense_reconciliation(self):",start)
    method=app[start:end]
    assert "captain_wage_legacy_account_reconciliation" in method
    assert "تصدير Excel" in method
    assert "print_treeview" in method
    assert "لا حذف ولا عكس ولا تعديل تلقائي" in method
