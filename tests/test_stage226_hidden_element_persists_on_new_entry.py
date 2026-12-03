from pathlib import Path

APP = (Path(__file__).resolve().parents[1] / "src" / "app.py").read_text(encoding="utf-8")


def test_hidden_element_has_recreation_stable_alias():
    assert "def _designer_widget_hidden_alias(self, widget):" in APP
    assert 'hidden-v1|{scope_name}' in APP


def test_new_form_reapplies_hidden_alias_when_exact_widget_key_changes():
    assert "alias = self._designer_widget_hidden_alias(child)" in APP
    assert 'if alias_cfg.get("hidden"):' in APP


def test_delete_saves_both_exact_and_stable_hidden_markers():
    start = APP.index("    def _designer_delete_selected(self")
    body = APP[start:APP.find("\\n    def ", start + 8)]
    assert 'cfg["hidden"] = True' in body
    assert 'self._designer_styles.setdefault(alias, {})["hidden"] = True' in body
