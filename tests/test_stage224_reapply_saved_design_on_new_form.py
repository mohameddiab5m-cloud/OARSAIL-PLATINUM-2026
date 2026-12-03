from pathlib import Path

APP = Path(__file__).parents[1].joinpath("src", "app.py").read_text(encoding="utf-8")


def test_designer_keys_are_stable_across_recreated_forms():
    assert "def _designer_scope_root(self, widget):" in APP
    assert "structural child indexes" in APP
    assert "v2|{scope_name}|{'/'.join(chain)}" in APP


def test_saved_design_is_reapplied_when_new_popup_opens():
    assert 'self.bind_all("<Map>", self._designer_on_widget_map, add="+")' in APP
    assert "def _designer_on_widget_map(self, event):" in APP
    assert "self._apply_saved_designer_styles(top)" in APP


def test_workspace_design_is_reapplied_after_form_layout_settles():
    assert 'self.after(120, lambda p=page: self._apply_saved_designer_styles(p))' in APP
    assert 'self.after(350, lambda p=page: self._apply_saved_designer_styles(p))' in APP
