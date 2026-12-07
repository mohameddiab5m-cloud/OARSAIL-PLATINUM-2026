from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_special_financial_reports_append_explicit_final_profit_or_loss_row():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    assert "financial_result_reports = {" in source
    assert "صافي الخسارة للفترة" in source
    assert "صافي الربح للفترة" in source
    assert 'rows.append((final_label, report_display_text(f"{result_net:,.2f} ج.م"), "total"))' in source


def test_general_report_always_places_posted_net_result_at_the_bottom():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    assert 'out.insert("","end",values=(len(out.get_children())+1,net_label,f"{net_value:,.2f} ج.م"),tags=("total",))' in source
    assert 'foreground="#A02020" if net_value < 0 else "#14733C"' in source


def test_print_and_excel_exports_keep_monetary_totals_without_summing_counts():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    assert "money_cols=self._report_money_columns(headers)" in source
    assert 'total_cells[idx]=f"{sum(nums):,.2f}"' in source
    assert 'total_cells=["الإجمالي"]+[""]*(len(headers)-1)' in source
