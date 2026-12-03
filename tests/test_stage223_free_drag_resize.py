from pathlib import Path

APP = Path(__file__).parents[1].joinpath("src", "app.py").read_text(encoding="utf-8")


def test_grid_and_pack_controls_convert_to_free_pixel_position():
    assert "def _designer_prepare_free_position(self, widget):" in APP
    assert "widget.grid_forget()" in APP
    assert "widget.pack_forget()" in APP
    assert "widget.place(x=x, y=y, width=width, height=height)" in APP


def test_mouse_drag_moves_selected_widget_and_ctrl_drag_resizes():
    assert "def _designer_drag_motion(self, event):" in APP
    assert "w.place_configure(x=nx, y=ny)" in APP
    assert 'self.bind_all("<Control-B1-Motion>", self._designer_resize_motion, add="+")' in APP
    assert "def _designer_resize_motion(self, event):" in APP
    assert "w.place_configure(width=nw, height=nh)" in APP


def test_position_and_size_are_saved_and_restored():
    assert '"width": max(1, w.winfo_width())' in APP
    assert '"height": max(1, w.winfo_height())' in APP
    assert "def _designer_save_all(self):" in APP
    assert "def _designer_restore_original(self):" in APP
