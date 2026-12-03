from pathlib import Path

APP = (Path(__file__).resolve().parents[1] / "src" / "app.py").read_text(encoding="utf-8")


def test_visual_designer_requires_authenticated_admin():
    assert 'def _designer_is_admin(self):' in APP
    assert 'self.user.get("role_code") == "ADMIN"' in APP
    assert 'وضع تصميم النماذج متاح لمدير النظام فقط' in APP


def test_design_mutations_have_admin_guards():
    for method in ("_designer_save_all", "_designer_restore_original", "_edit_designer_selection", "_designer_delete_selected"):
        start = APP.index(f"    def {method}(self")
        body = APP[start:APP.find("\n    def ", start + 8)]
        assert "self._designer_is_admin()" in body


def test_selected_element_can_be_hidden_and_persisted():
    assert 'text="حذف/إخفاء العنصر المحدد"' in APP
    assert 'cfg["hidden"] = True' in APP
    assert 'if cfg.get("geometry") and not cfg.get("hidden"):' in APP
