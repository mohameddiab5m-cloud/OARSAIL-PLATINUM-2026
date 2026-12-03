from pathlib import Path

APP = (Path(__file__).resolve().parents[1] / "src" / "app.py").read_text(encoding="utf-8")


def test_properties_dialog_uses_pixel_dimensions_for_controls():
    assert "العرض بالبكسل" in APP
    assert "الارتفاع بالبكسل" in APP
    assert "pixel_width=max(24,int(vars[\"width\"].get()))" in APP
    assert "pixel_height=max(18,int(vars[\"height\"].get()))" in APP


def test_properties_dialog_applies_pixel_geometry_without_widget_character_limits():
    assert "self._designer_prepare_free_position(w)" in APP
    assert 'w.place_configure(width=pixel_width,height=pixel_height)' in APP
    assert 'cfg["geometry"]=["place",{' in APP


def test_ctrl_drag_is_reserved_for_resize():
    assert "def _designer_resize_motion(self, event):" in APP
    assert "0x0004" in APP
    assert "do not let the move handler compete" in APP
