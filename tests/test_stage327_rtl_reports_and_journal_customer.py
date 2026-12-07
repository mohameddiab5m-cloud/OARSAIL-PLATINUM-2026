from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")


def test_stage330_version_and_stage_are_aligned():
    assert (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip() == "71.9.181"
    assert "APP_STAGE = 406" in APP


def test_journal_report_includes_customer_or_trainee_name():
    assert "اسم العميل / المتدرب" in APP
    assert "WHEN 'REVENUE' THEN (SELECT NULLIF(TRIM(r.customer_name),'')" in APP
    assert "WHEN 'SUBSCRIPTION' THEN (SELECT NULLIF(TRIM(s.customer_name),'')" in APP
    assert 'row["customer_name"]="الاسم غير مسجل"' in APP


def test_all_shared_table_pages_render_columns_right_to_left():
    assert 'displaycolumns=[x[0] for x in reversed(columns)]' in APP


def test_excel_and_print_exports_reverse_columns_for_rtl():
    assert APP.count("keys,positions=report_visible_tree_columns(tree)") >= 3
    assert "ws.sheet_view.rightToLeft=True" in APP
    assert "<html lang='ar' dir='rtl'>" in APP
