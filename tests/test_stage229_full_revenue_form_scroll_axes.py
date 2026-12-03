from pathlib import Path

APP = (Path(__file__).resolve().parents[1] / "src" / "app.py").read_text(encoding="utf-8")
PAGE = APP[APP.find("    def revenue_entry_page"):APP.find("\\n    def _apply_revenue_shell_mode")]


def test_both_scrollbars_are_always_created_for_revenue_form():
    assert 'orient="vertical"' in PAGE
    assert 'orient="horizontal"' in PAGE
    assert "form_vscroll.grid(row=0, column=2, sticky=\"ns\")" in PAGE
    assert "form_hscroll.grid(row=1, column=1, sticky=\"ew\")" in PAGE


def test_form_has_minimum_width_and_dynamic_full_content_scrollregion():
    assert "minsize=145" in PAGE
    assert "form.winfo_reqwidth()" in PAGE
    assert "form.winfo_reqheight()" in PAGE
    assert "form_canvas.configure(scrollregion=(0, 0, requested_width," in PAGE
    assert "form_canvas.after(120, _refresh_revenue_form_scrollregion)" in PAGE


def test_horizontal_and_vertical_mousewheel_scrolling_supported():
    assert '"<Shift-MouseWheel>"' in PAGE
    assert 'form_canvas.xview_scroll(step * 3, "units")' in PAGE
    assert 'form_canvas.yview_scroll(step, "units")' in PAGE


def test_revenue_controls_and_accounting_fields_remain_present():
    for item in ("payment_headers=", '"customer"', '"phone"', '"reservation"',
                 '"water_date"', '"cash"', '"bank"', '"vodafone"', '"waffarha"',
                 "def save_revenue():"):
        assert item in PAGE
