from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "src" / "app.py"


def test_direct_forms_keep_standard_windows_caption_controls():
    source = APP.read_text(encoding="utf-8")
    start = source.index("def open_direct_activity_registration")
    end = source.index("def daily_operations_page", start)
    direct_forms = source[start:end]
    assert 'win.overrideredirect(False)' in direct_forms
    assert 'win.wm_attributes("-toolwindow", False)' in direct_forms
    assert 'win.resizable(True, True)' in direct_forms


def test_direct_forms_have_minimize_maximize_and_restore_controls():
    source = APP.read_text(encoding="utf-8")
    start = source.index("def open_direct_activity_registration")
    end = source.index("def daily_operations_page", start)
    direct_forms = source[start:end]
    assert '("تصغير",minimize_direct_window)' in direct_forms
    assert '("تكبير",maximize_direct_window)' in direct_forms
    assert '("استعادة",restore_direct_window)' in direct_forms
