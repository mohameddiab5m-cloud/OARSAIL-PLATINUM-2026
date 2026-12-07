from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")


def test_boards_operating_days_are_manual_not_inferred_on_owner_selection():
    block = APP[APP.index("def show_kayak_owner_management"):APP.index("def show_kayak_owner_statement")]
    assert 'settlement_operating_days_var.set(str(max(' not in block
    assert 'أيام التشغيل' in block
    assert 'operating_days=operating_days' in block


def test_consolidated_report_includes_captain_and_owner_settlement_details():
    assert 'كشف أجور الكباتن — تفصيلي بالمبالغ المدفوعة فعلياً دون تكرار' in APP
    assert 'كابتن كاياك —' in APP
    assert 'كابتن تجديف —' in APP
    assert 'db.kayak_owner_settlements_list(date_from=date_from,date_to=date_to' in APP
    assert 'توجد تسويات غير معتمدة' in APP
    assert 'صافي الربح / الخسارة طبقاً لدفتر اليومية الموحد' in APP
