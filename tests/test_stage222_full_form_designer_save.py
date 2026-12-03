from pathlib import Path

APP = Path(__file__).parents[1].joinpath("src", "app.py").read_text(encoding="utf-8")


def test_full_form_designer_toolbar_has_explicit_save_preview_undo_restore():
    assert 'text="حفظ التعديلات",command=self._designer_save_all' in APP
    assert 'text="معاينة / وضع التشغيل",command=self._designer_stop_preview' in APP
    assert 'text="تراجع",command=self._designer_undo' in APP
    assert 'text="استعادة التصميم الأصلي",command=self._designer_restore_original' in APP


def test_full_form_layout_snapshot_and_save_are_outside_finance_database():
    assert "def _designer_capture_form_snapshot(self):" in APP
    assert "def _designer_save_all(self):" in APP
    assert "self._designer_file().write_text(" in APP
    assert "def _designer_walk_widgets(self, root=None):" in APP


def test_design_mode_exposes_whole_form_drag_canvas():
    assert "وضع تصميم النموذج بالكامل" in APP
    assert 'self.bind_all("<B1-Motion>", self._designer_drag_motion, add="+")' in APP
