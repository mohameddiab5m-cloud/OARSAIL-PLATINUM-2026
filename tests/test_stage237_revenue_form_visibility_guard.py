from pathlib import Path

APP = (Path(__file__).resolve().parents[1] / "src" / "app.py").read_text(encoding="utf-8")


def test_revenue_workspace_ignores_stale_designer_visibility_and_geometry():
    assert 'protect_revenue_layout = (getattr(self, "current_workspace_kind", None) == "revenues")' in APP
    assert 'if cfg.get("hidden") and not protect_revenue_layout:' in APP
    assert 'if cfg.get("geometry") and not cfg.get("hidden"):\n                            if protect_revenue_layout:' in APP
    assert 'if protect_revenue_layout:' in APP


def test_revenue_form_keeps_a_dedicated_green_save_action():
    assert 'OarActionButton(actionbar,text="حفظ الإيراد",command=save_revenue,bg="#087A36",fg="white"' in APP
    assert 'active_revenue_save["callback"] = save_revenue' in APP
