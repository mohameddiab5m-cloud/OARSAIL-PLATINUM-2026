from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "src" / "app.py"


def captain_rate_source():
    source = APP.read_text(encoding="utf-8")
    start = source.index("def open_kayak_captain_rate_dialog")
    end = source.index("def reception_rowing_menu", start)
    return source[start:end]


def test_captain_fields_allow_free_typing_and_dropdown_selection():
    source = captain_rate_source()
    assert 'state="normal"' in source
    assert 'values=options' in source
    assert "return captain_lookup.get(value,value)" in source
    assert "A manually typed full name is passed through as text." in source


def test_launch_captain_field_also_allows_manual_full_name():
    source = captain_rate_source()
    assert "launch_box.configure(state=\"normal\")" in source
    assert 'self.attach_captain_name_picker(launch_box,options[1:])' in source


def test_rate_form_has_minimize_maximize_restore_controls():
    source = captain_rate_source()
    assert '("تصغير",minimize_rate_window)' in source
    assert '("تكبير",maximize_rate_window)' in source
    assert '("استعادة",restore_rate_window)' in source
