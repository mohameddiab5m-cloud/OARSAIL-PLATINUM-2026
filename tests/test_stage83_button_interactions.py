from pathlib import Path
import re

APP = Path(__file__).resolve().parents[1] / "src" / "app.py"


def test_native_buttons_have_hover_press_focus_and_disabled_states():
    source = APP.read_text(encoding="utf-8")
    assert "class OarActionButton(tk.Button)" in source
    for event in ("<Enter>", "<Leave>", "<ButtonPress-1>", "<ButtonRelease-1>", "<FocusIn>", "<FocusOut>"):
        assert event in source
    assert "self.DISABLED" in source
    assert "cursor=\"hand2\"" in source


def test_ttk_buttons_have_global_state_maps():
    source = APP.read_text(encoding="utf-8")
    assert 'self.style.map("TButton"' in source
    for state in ('"disabled"', '"pressed"', '"active"', '"focus"'):
        assert state in source
    assert 'font=("Segoe UI", 10, "bold")' in source


def test_all_classic_app_buttons_use_the_polished_button_class():
    source = APP.read_text(encoding="utf-8")
    # The subclass declaration is the only legitimate tk.Button reference.
    assert re.search(r"(?<!t)tk\.Button\(", source) is None
    assert "OarActionButton(" in source
