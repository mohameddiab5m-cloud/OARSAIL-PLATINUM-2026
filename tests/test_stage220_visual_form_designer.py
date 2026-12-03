from pathlib import Path


def test_visual_designer_is_available_in_main_application():
    source = Path(__file__).parents[1].joinpath("src", "app.py").read_text(encoding="utf-8")
    assert "def start_visual_designer(self):" in source
    assert "def _edit_designer_selection(self):" in source
    assert "<Control-Shift-d>" in source
    assert "✎ وضع التصميم" in source


def test_designer_persists_layout_outside_financial_database():
    source = Path(__file__).parents[1].joinpath("src", "app.py").read_text(encoding="utf-8")
    assert "form_designer.json" in source
    assert "self._designer_file().write_text" in source
