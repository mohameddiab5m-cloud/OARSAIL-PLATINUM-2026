from pathlib import Path


def _direct_form_source():
    source = Path(__file__).resolve().parents[1] / "src" / "app.py"
    text = source.read_text(encoding="utf-8")
    start = text.index("    def open_direct_activity_registration(")
    end = text.index("    def daily_operations_page(", start)
    return text[start:end]


def test_direct_forms_include_activity_revenue_register_and_search():
    source = _direct_form_source()
    assert "سجل الإيرادات المسجلة" in source
    assert "SELECT r.revenue_id,r.revenue_date,r.customer_name" in source
    assert "search_var.trace_add(\"write\",apply_direct_search)" in source


def test_direct_forms_include_record_navigation_and_edit_action():
    source = _direct_form_source()
    for label in ("الأول", "السابق", "التالي", "الأخير"):
        assert f'("{label}",' in source
    assert 'text="تعديل المحدد"' in source
    assert 'self.correct_selected_revenue_financial_record("subscriptions" if is_rowing else "kayak_revenue")' in source


def test_saving_direct_revenue_refreshes_register_without_closing_form():
    source = _direct_form_source()
    assert "refresh_direct_register(select_id=result['revenue_id'])" in source
    assert "command=win.destroy" in source  # explicit close button only
    assert "self.refresh_current()" in source
