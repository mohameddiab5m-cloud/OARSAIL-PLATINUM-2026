from pathlib import Path

APP = (Path(__file__).resolve().parents[1] / "src" / "app.py").read_text(encoding="utf-8")


def _method_body(name):
    start = APP.index(f"    def {name}(")
    next_method = APP.find("\n    def ", start + 1)
    return APP[start:] if next_method < 0 else APP[start:next_method]


def test_admin_gate_checks_authenticated_role_code():
    body = _method_body("require_admin_correction")
    assert 'self.user.get("role_code") == "ADMIN"' in body
    assert "تعديل السجلات والبيانات السابقة متاح لمدير النظام فقط" in body


def test_record_correction_entry_points_require_admin():
    guarded = [
        "edit_selected_master_record",
        "toggle_selected_master_record",
        "edit_selected_record_fields",
        "correct_selected_subscription_sale",
        "edit_selected_record_date",
        "edit_selected_kayak_captain_rates",
        "edit_selected_customer",
        "edit_selected_captain",
    ]
    for name in guarded:
        assert "self.require_admin_correction()" in _method_body(name), name
