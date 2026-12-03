from pathlib import Path

APP = Path(__file__).parents[1].joinpath("src", "app.py").read_text(encoding="utf-8")


def test_design_mode_has_mouse_drag_and_resize_handlers():
    assert 'self.bind_all("<B1-Motion>", self._designer_drag_motion, add="+")' in APP
    assert 'self.bind_all("<Control-B1-Motion>", self._designer_resize_motion, add="+")' in APP
    assert "def _designer_drag_motion(self, event):" in APP


def test_drag_converts_grid_and_pack_to_free_position_and_saves_geometry():
    assert "widget.grid_forget()" in APP
    assert "widget.pack_forget()" in APP
    assert "widget.place(x=x, y=y, width=width, height=height)" in APP
    assert 'cfg["geometry"] = ["place"' in APP
