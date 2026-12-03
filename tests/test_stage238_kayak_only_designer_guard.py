from pathlib import Path

APP = (Path(__file__).resolve().parents[1] / "src" / "app.py").read_text(encoding="utf-8")


def test_designer_guard_protects_every_revenue_workspace():
    # Stage366 deliberately widened the guard: saved designer settings must
    # not hide critical fields in any revenue form, not just Kayak.
    assert 'protect_revenue_layout = (getattr(self, "current_workspace_kind", None) == "revenues")' in APP
    assert 'if protect_revenue_layout:' in APP
    assert 'self._active_revenue_code = code' in APP


def test_revenue_save_button_remains_wired_to_save_handler():
    assert 'OarActionButton(actionbar,text="حفظ الإيراد",command=save_revenue,bg="#087A36",fg="white"' in APP
    assert 'active_revenue_save["callback"] = save_revenue' in APP


def test_revenue_save_validates_payment_sum():
    assert 'abs(sum(parts.values())-net_amount)>0.009' in APP
    assert 'تم حفظ العملية بنجاح.' in APP
