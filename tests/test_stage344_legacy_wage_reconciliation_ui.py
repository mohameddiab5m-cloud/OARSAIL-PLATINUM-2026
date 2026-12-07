from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_kayak_paid_wage_register_is_reachable_from_main_dashboard():
    app=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
    assert 'سجل صرف أجور كباتن الكاياك' in app
    assert '"kayak_paid_wages":self.show_paid_kayak_captain_wages' in app
    assert 'def show_paid_kayak_captain_wages(self):' in app

def test_paid_wage_register_has_no_reconciliation_status_and_is_exportable():
    app=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
    start=app.index('    def show_paid_kayak_captain_wages(self):')
    end=app.index('    def show_supplier_expense_reconciliation(self):',start)
    method=app[start:end]
    assert 'list_paid_kayak_captain_wages' in method
    assert 'تصدير Excel' in method
    assert 'print_treeview' in method
    assert 'حالة المطابقة' not in method
    assert 'غير مرتبط بسند صرف' not in method
