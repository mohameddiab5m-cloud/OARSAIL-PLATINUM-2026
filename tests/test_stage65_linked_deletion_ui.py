from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test_financial_workspaces_expose_linked_delete_and_confirm_it():
    app=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
    assert 'إلغاء الإيراد المحدد' in app and 'إلغاء المصروف المحدد' in app
    assert 'إلغاء صرف الأجر المحدد بقيد عكسي' in app and 'إلغاء الاشتراك' in app
    assert 'askyesno("تأكيد إلغاء العملية"' in app
    assert 'db.delete_financial_source(source_type,sid' in app
    assert 'لن يُحذف أي سجل ولن يُنشأ قيد عكسي' in app
def test_financial_correction_screen_is_not_part_of_the_ui():
    app=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
    assert 'def financial_corrections_page(' not in app
    assert 'def correct_selected_financial_source(' not in app
