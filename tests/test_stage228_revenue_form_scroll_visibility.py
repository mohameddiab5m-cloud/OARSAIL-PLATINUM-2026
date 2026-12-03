from pathlib import Path

APP = (Path(__file__).resolve().parents[1] / "src" / "app.py").read_text(encoding="utf-8")


def test_revenue_form_has_vertical_and_horizontal_scrollbars():
    assert 'form_vscroll = ttk.Scrollbar(content_area, orient="vertical"' in APP
    assert 'form_hscroll = ttk.Scrollbar(content_area, orient="horizontal"' in APP
    assert 'form_canvas.configure(yscrollcommand=form_vscroll.set' in APP
    assert 'xscrollcommand=form_hscroll.set' in APP


def test_revenue_form_content_is_not_clipped_by_fixed_viewport():
    assert 'form_canvas.create_window((0, 0), window=form, anchor="nw")' in APP
    assert 'form_canvas.configure(scrollregion=(0, 0, requested_width,' in APP
    assert 'form_canvas.yview_scroll(step, "units")' in APP


def test_collection_breakdown_and_revenue_controls_remain_in_form():
    assert 'payment_headers=["م","طريقة التحصيل","الحساب المحاسبي","المبلغ",' in APP
    assert 'def save_revenue():' in APP
    assert 'OarActionButton' in APP
