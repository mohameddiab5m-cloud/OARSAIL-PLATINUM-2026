from pathlib import Path

APP = (Path(__file__).resolve().parents[1] / "src" / "app.py").read_text(encoding="utf-8")


def test_designer_guard_protects_all_revenue_activity_forms():
    # Stage364 intentionally widened the old Kayak-only guard to the full
    # revenue workspace so saved layouts cannot hide or relocate form fields.
    assert 'protect_revenue_layout = (getattr(self, "current_workspace_kind", None) == "revenues")' in APP
    assert 'cfg.get("hidden") and not protect_revenue_layout' in APP
    assert 'if protect_revenue_layout:' in APP
    assert 'self._active_revenue_code = code' in APP


def test_revenue_save_button_remains_wired_to_save_handler():
    assert 'OarActionButton(actionbar,text="حفظ الإيراد",command=save_revenue,bg="#087A36",fg="white"' in APP
    assert 'active_revenue_save["callback"] = save_revenue' in APP


def test_revenue_save_validates_payment_sum():
    assert 'abs(sum(parts.values())-net_amount)>0.009' in APP
    assert 'تم حفظ العملية بنجاح.' in APP
